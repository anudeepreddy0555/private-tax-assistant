import SwiftUI
import Vision
import PDFKit
import UniformTypeIdentifiers

enum ReaderError: LocalizedError {
    case invalid, large, empty, ocr
    var errorDescription: String? {
        switch self {
        case .ocr: return "Local scan recognition failed. Paste text or use a PDF with selectable text."
        case .invalid: return "Cannot read this file. Try an unlocked PDF, image or UTF-8 text."
        case .large: return "Choose a file under 25 MB with up to 12 pages and 100,000 characters."
        case .empty: return "No text detected. Try a clearer scan or paste the text."
        }
    }
}

func recognize(_ image: CGImage) throws -> String {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["en-US"]
    request.usesLanguageCorrection = false
    do { try VNImageRequestHandler(cgImage: image).perform([request]) } catch { throw ReaderError.ocr }
    return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}

func readFile(_ url: URL) throws -> String {
    let access = url.startAccessingSecurityScopedResource()
    defer { if access { url.stopAccessingSecurityScopedResource() } }
    let attributes = try url.resourceValues(forKeys: [.fileSizeKey,.isRegularFileKey])
    guard attributes.isRegularFile == true, (attributes.fileSize ?? Int.max) < 25000000 else { throw ReaderError.large }
    
    switch url.pathExtension.lowercased() {
    case "txt": return try String(contentsOf: url, encoding: .utf8)
    case "pdf":
        guard let pdf = PDFDocument(data: try Data(contentsOf: url)), !pdf.isLocked else { throw ReaderError.invalid }
        guard pdf.pageCount <= 12 else { throw ReaderError.large }
        return try (0..<pdf.pageCount).map { index in
            try autoreleasepool {
                guard let page = pdf.page(at:index) else { throw ReaderError.invalid }
                if let text = page.string, !text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty { return text }
                let thumbnail = page.thumbnail(of: CGSize(width:2400,height:3000), for:.cropBox)
                guard let image = thumbnail.cgImage(forProposedRect:nil,context:nil,hints:nil) else { throw ReaderError.invalid }
                return try recognize(image)
            }
        }.joined(separator:"\n")
    default:
        guard let source = CGImageSourceCreateWithData(try Data(contentsOf: url) as CFData,nil),
              let image = CGImageSourceCreateThumbnailAtIndex(source,0,[
                kCGImageSourceCreateThumbnailFromImageAlways:true,
                kCGImageSourceCreateThumbnailWithTransform:true,
                kCGImageSourceThumbnailMaxPixelSize:3500] as CFDictionary)
        else { throw ReaderError.invalid }
        return try recognize(image)
    }
}

do {
    let text = try readFile(URL(fileURLWithPath:CommandLine.arguments[1]))
    guard text.count <= 100000 else { throw ReaderError.large }
    print(text, terminator:"")
} catch {
    FileHandle.standardError.write(Data((error as? ReaderError ?? .invalid).localizedDescription.utf8))
    exit(1)
}
