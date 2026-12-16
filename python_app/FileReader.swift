import SwiftUI
import Vision
import PDFKit
import UniformTypeIdentifiers

enum ReaderError: LocalizedError {
    case invalid, large, empty, ocr
    var errorDescription: String? {
        switch self {
        case .ocr: return "Local scan recognition failed. Use a PDF with selectable text."
        case .invalid: return "Cannot read this file. Try an unlocked PDF, image or UTF-8 text."
        case .large: return "Choose a file under 25 MB with up to 12 pages and 100,000 characters."
        case .empty: return "No text detected. Try a clearer scan or a PDF with selectable text."
        }
    }
}

struct PageText {
    var text: String
    var words: [[Any]] = []
    init(_ text:String) { self.text = text }
    mutating func add(_ word:String, _ rect:CGRect) {
        guard rect.width > 0, rect.height > 0, rect.midX.isFinite, rect.midY.isFinite else { return }
        words.append([word,Double(rect.minX),Double(-rect.midY),Double(rect.height)])
    }
}
struct Document {
    let pages:[PageText]
    var text:String { pages.map { $0.text }.joined(separator:"\n") }
    var request:[String:Any] { ["document":text,"pages":pages.map { $0.words }] }
}
func recognize(_ image: CGImage) throws -> PageText {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["en-US"]
    request.usesLanguageCorrection = false
    do { try VNImageRequestHandler(cgImage: image).perform([request]) } catch { throw ReaderError.ocr }
    var page = PageText("")
    for item in request.results ?? [] {
        guard let line = item.topCandidates(1).first else { continue }
        page.text += line.string + "\n"
        for word in line.string.split(whereSeparator: { $0.isWhitespace }) {
            if let rect = try? line.boundingBox(for: word.startIndex..<word.endIndex)?.boundingBox {
                page.add(String(word),rect)
            }
        }
    }
    return page
}

func readFile(_ url: URL, scan: Bool = false) throws -> Document {
    let access = url.startAccessingSecurityScopedResource()
    defer { if access { url.stopAccessingSecurityScopedResource() } }
    let attributes = try url.resourceValues(forKeys: [.fileSizeKey,.isRegularFileKey])
    guard attributes.isRegularFile == true, (attributes.fileSize ?? Int.max) < 25000000 else { throw ReaderError.large }
    
    switch url.pathExtension.lowercased() {
    case "txt": return Document(pages:[PageText(try String(contentsOf: url, encoding: .utf8))])
    case "pdf":
        guard let pdf = PDFDocument(data: try Data(contentsOf: url)), !pdf.isLocked else { throw ReaderError.invalid }
        guard pdf.pageCount <= 12 else { throw ReaderError.large }
        return Document(pages:try (0..<pdf.pageCount).map { index in
            try autoreleasepool {
                guard let page = pdf.page(at:index) else { throw ReaderError.invalid }
                if !scan, let text = page.string, !text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty {
                    guard text.count <= 100000 else { throw ReaderError.large }
                    var output = PageText(text)
                    let area = page.bounds(for:.cropBox)
                    for line in page.selection(for:area)?.selectionsByLine() ?? [] {
                        guard let content = line.string, line.numberOfTextRanges(on:page) > 0 else { continue }
                        let base = line.range(at:0,on:page).location
                        for word in content.split(whereSeparator: { $0.isWhitespace }) {
                            let local = NSRange(word.startIndex..<word.endIndex,in:content)
                            let range = NSRange(location:base+local.location,length:local.length)
                            if NSMaxRange(range) <= page.numberOfCharacters,
                               let selection = page.selection(for:range) {
                                output.add(String(word),selection.bounds(for:page))
                            }
                        }
                    }
                    return output
                }
                let thumbnail = page.thumbnail(of: CGSize(width:2400,height:3000), for:.cropBox)
                guard let image = thumbnail.cgImage(forProposedRect:nil,context:nil,hints:nil) else { throw ReaderError.invalid }
                return try recognize(image)
            }
        })
    default:
        guard let source = CGImageSourceCreateWithData(try Data(contentsOf: url) as CFData,nil),
              let image = CGImageSourceCreateThumbnailAtIndex(source,0,[
                kCGImageSourceCreateThumbnailFromImageAlways:true,
                kCGImageSourceCreateThumbnailWithTransform:true,
                kCGImageSourceThumbnailMaxPixelSize:3500] as CFDictionary)
        else { throw ReaderError.invalid }
        return Document(pages:[try recognize(image)])
    }
}

