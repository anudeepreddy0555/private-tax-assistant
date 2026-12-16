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

struct Mask {
    static let field = try! NSRegularExpression(pattern:#"(?i)\b(?:box\s*1(?!\d)|(?:annual |gross |base )?salary|(?:taxable )?wages(?:[,\s]+tips[,\s]+(?:other )?compensation)?|federal income tax withheld|social security wages|social security tax withheld|medicare wages(?: and tips)?|medicare tax withheld|state wages(?:[,\s]+tips[,\s]+etc\.?)?|state income tax|local wages|local income tax)\b"#)
    static let amount = #"\$?\s*(?:\d{1,3}(?:,\d{3})+|\d{1,8})(?:\.\d{1,2})?"#
    static func currency(_ raw:String) -> String? {
        let trimmed = raw.trimmingCharacters(in:.whitespacesAndNewlines)
        guard trimmed.range(of:"^"+amount+"$",options:.regularExpression) != nil else { return nil }
        return "$"+trimmed.filter { !$0.isWhitespace && $0 != "$" }
    }
    static func salary(_ input:String) -> String? {
        let lines = input.components(separatedBy:.newlines).filter { !$0.trimmingCharacters(in:.whitespaces).isEmpty }
        var candidates = Set<String>()
        for (i,line) in lines.enumerated() {
            let s = line as NSString
            let hits = field.matches(in:line,range:NSRange(location:0,length:s.length))
            guard let hit = hits.first else { continue }
            let key = s.substring(with:hit.range).lowercased()
            guard key.contains("salary") || key.hasPrefix("box") || key.hasPrefix("wages") || key.hasPrefix("taxable") else { continue }
            let end = NSMaxRange(hit.range)
            var tail = s.substring(with:NSRange(location:end,length:(hits.dropFirst().first?.range.location ?? s.length)-end))
            tail = tail.replacingOccurrences(of:#"(?i)^[\s:=(]*(?:is\s+|of\s+)?(?:USD\s*)?"#,with:"",options:.regularExpression)
            if tail.isEmpty && i+1 < lines.count {
                if let value = currency(lines[i+1]) { candidates.insert(value) }
            } else if let range = tail.range(of:"^"+amount+#"(?=$|\s|[.,;)](?:\s|$))"#,options:.regularExpression),
                      let value = currency(String(tail[range])), value.count > 3 || tail.hasPrefix("$") {
                candidates.insert(value)
            }
        }
        return candidates.count == 1 ? candidates.first : nil
    }
    static func draft(_ input:String, pay:String) -> String {
        let name = input.localizedCaseInsensitiveContains("Jordan Ellis") ? "Morgan Vale" : "Jordan Ellis"
        let company = input.localizedCaseInsensitiveContains("Cedar Finch") ? "Moss Harbor Labs" : "Cedar Finch Studios"
        let id = input.contains("900-00-4826") ? "901-00-7352" : "900-00-4826"
        let employerID = input.contains("00-3148257") ? "00-5824136" : "00-3148257"
        let sentence = currency(pay).map { "The reported pay was \($0)." } ?? "[Enter the reported pay before copying.]"
        return "\(name) worked for \(company). \(sentence) For this example, the employee’s SSN is \(id) and the employer’s EIN is \(employerID).\n\nThe names and identification numbers are fictional. The pay amount is real."
    }

}

struct Chat: View {
    @State private var input = ""
    @State private var source = ""
    @State private var draft = ""
    @State private var pay = ""
    @State private var reviewed = false
    @State private var busy = false
    @State private var status = ""
    @State private var picker = false
    let green = Color(red:0.08,green:0.49,blue:0.38)

    func process(_ text:String) {
        guard text.count <= 100000 else { status = ReaderError.large.localizedDescription; return }
        guard !text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { status = ReaderError.empty.localizedDescription; return }
        source = text
        input = ""
        pay = Mask.salary(text) ?? ""
        regenerate()
    }
    func regenerate() {
        reviewed = false
        status = ""
        draft = Mask.draft(source,pay:pay)
    }
    func editor(_ content:Binding<String>) -> some View {
        TextEditor(text:content).font(.system(size:14,design:.monospaced))
            .disableAutocorrection(true).scrollContentBackground(.hidden).padding(12)
            .background(Color(nsColor:.textBackgroundColor),in:RoundedRectangle(cornerRadius:14))
            .overlay(RoundedRectangle(cornerRadius:14).stroke(.secondary.opacity(0.2)))
    }
    var body: some View {
        VStack(spacing:18) {
            HStack {
                Image(systemName:"lock.shield.fill").font(.title).foregroundStyle(green)
                Text("Private Draft").font(.title2.bold())
                Spacer()
                Label("On this Mac",systemImage:"network.slash").foregroundStyle(.secondary)
                Button("New chat") {
                    input = ""; source = ""; draft = ""; reviewed = false; pay = ""; status = ""
                }.disabled(busy)
            }
            Divider()
            if source.isEmpty {
                Spacer()
                Image(systemName:"doc.viewfinder").font(.system(size:46)).foregroundStyle(green)
                Text("Create a private pay summary").font(.largeTitle.bold())
                Text("Add a file or paste text. You’ll review a masked draft before copying.").foregroundStyle(.secondary)
                Spacer()
                editor($input).frame(height:130).overlay(alignment:.topLeading) {
                    if input.isEmpty { Text("Paste private text here…").foregroundStyle(.secondary).padding(18).allowsHitTesting(false) }
                }
                HStack {
                    Button { picker = true } label: { Label("Add file",systemImage:"paperclip") }
                    Text("PDF, PNG, JPEG, HEIC or TXT").foregroundStyle(.secondary)
                    Spacer()
                    if busy { ProgressView().controlSize(.small); Text("Reading locally…") }
                    Button("Create summary") { process(input) }.buttonStyle(.borderedProminent).disabled(input.isEmpty)
                }.disabled(busy)
            } else {
                HStack(alignment:.top,spacing:20) {
                    VStack(alignment:.leading) {
                        Label("Private original",systemImage:"lock.fill").font(.headline)
                        ScrollView {
                            Text(source).font(.system(size:14,design:.monospaced)).frame(maxWidth:.infinity,alignment:.leading).padding()
                        }.background(.secondary.opacity(0.07),in:RoundedRectangle(cornerRadius:14))
                    }
                    VStack(alignment:.leading) {
                        Label("Editable draft",systemImage:"square.and.pencil").font(.headline).foregroundStyle(green)
                        editor($draft).onChange(of:draft) { _,_ in reviewed = false; status = "" }
                    }
                }
                HStack {
                    Text("Real salary / W-2 Box 1")
                    TextField("Enter amount",text:$pay).frame(width:145).onChange(of:pay) { _,_ in regenerate() }
                    Text("Verify before sharing. Changing pay resets draft edits.").foregroundStyle(.secondary)
                    Spacer()
                }
                HStack {
                    Toggle("I reviewed this draft for private information",isOn:$reviewed)
                    Spacer()
                    Button("Copy reviewed draft") {
                        let board = NSPasteboard.general
                        board.prepareForNewContents(with: .currentHostOnly)
                        let item = NSPasteboardItem()
                        item.setString(draft,forType:.string)
                        item.setData(Data(),forType:NSPasteboard.PasteboardType("org.nspasteboard.ConcealedType"))
                        status = board.writeObjects([item]) ? "Copied. Paste manually in ChatGPT when ready." : "Copy failed."
                    }.buttonStyle(.borderedProminent).disabled(!reviewed || draft.isEmpty || Mask.currency(pay) == nil)
                }
                Text("Copy is limited to this Mac. Other apps, including clipboard managers, may still read the draft.").font(.caption).foregroundStyle(.secondary)
            }
            if !status.isEmpty { Text(status).font(.callout.bold()) }
        }.padding(26).frame(minWidth:830,minHeight:590).tint(green)
        .fileImporter(isPresented:$picker,allowedContentTypes:[.pdf,.png,.jpeg,.heic,.plainText]) { result in
            guard let url = try? result.get() else { return }
            busy = true; status = ""
            Task {
                defer { busy = false }
                do {
                    let value = try await Task.detached { try readFile(url) }.value
                    process(value)
                } catch { status = (error as? ReaderError ?? .invalid).localizedDescription }
            }
        }
    }
}

@main struct PrivateDraft: App {
    init() {
        if CommandLine.arguments.contains("--test") {
            let example = "Alice Smith 123-45-6789\n12 Main St\nEIN 12-3456789\na@example.com\n2 Federal income tax withheld 1,234.56"
            for sample in ["Salary: $85,000.00","1 Wages, tips, other compensation\n85,000.00","My salary is 85,000.00 and I work here."] {
                let source = example + "\n" + sample
                let value = Mask.draft(source,pay:Mask.salary(source) ?? "")
                for secret in ["Alice","Main","6789","example.com","3456789","1,234.56"] { precondition(!value.contains(secret)) }
                precondition(value.contains("$85,000.00") && value.contains("Jordan Ellis"))
            }
            precondition(Mask.salary("Social security wages 50000") == nil)
            precondition(Mask.salary("Salary 123-45-6789") == nil)
            let file = URL(fileURLWithPath:".build/test.pdf")
            var rect = CGRect(x:0,y:0,width:600,height:800)
            let pdf = CGContext(file as CFURL,mediaBox:&rect,nil)!
            pdf.beginPDFPage(nil)
            let line = CTLineCreateWithAttributedString(NSAttributedString(string:"Federal income tax withheld 123.45",attributes:[.font:NSFont.systemFont(ofSize:20)]))
            pdf.textPosition = CGPoint(x:30,y:600)
            CTLineDraw(line,pdf)
            pdf.endPDFPage()
            pdf.closePDF()
            let extracted = try! readFile(file)
            precondition(extracted.contains("123.45"))
            let page = PDFDocument(url:file)!.page(at:0)!
            let bitmap = page.thumbnail(of:CGSize(width:1200,height:1600),for:.cropBox)
            do { let ocr = try recognize(bitmap.cgImage(forProposedRect:nil,context:nil,hints:nil)!)
            print("OCR check:",ocr.contains("123.45")) } catch { print(error) }; print("PDF and mask checks passed")
            exit(0)
        }
    }
    var body: some Scene {
        Window("Private Draft",id:"main") { Chat() }.defaultSize(width:990,height:700)
    }
}
