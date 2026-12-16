import SwiftUI

let offlineContainer = ProcessInfo.processInfo.environment["PRIVATE_REFUND_CONTAINER"] == "1"

func worker(_ input:[String:Any]) throws -> [String:String] {
    let task = Process(), send = Pipe(), receive = Pipe()
    task.executableURL = URL(fileURLWithPath:CommandLine.arguments[1])
    let folder = URL(fileURLWithPath:CommandLine.arguments[0]).deletingLastPathComponent()
    task.arguments = ["-B", folder.appendingPathComponent("app.py").path,"--worker"]
    if offlineContainer {
        task.executableURL = URL(fileURLWithPath:"/bin/bash")
        task.arguments = [folder.deletingLastPathComponent().appendingPathComponent("container/run.sh").path,
                          input["review"] as? Bool == true ? "review" : "calculate"]
    }
    task.standardInput = send
    task.standardOutput = receive
    try task.run()
    try send.fileHandleForWriting.write(contentsOf:JSONSerialization.data(withJSONObject:input))
    try send.fileHandleForWriting.close()
    let data = receive.fileHandleForReading.readDataToEndOfFile()
    task.waitUntilExit()
    if offlineContainer && task.terminationStatus != 0 {
        let message = "Offline container unavailable. Check Docker Desktop. No fallback was used."
        return ["error":message,"notes":message,"boxed":message]
    }
    return try JSONDecoder().decode([String:String].self,from:data)
}

let payKey = "Box 1 · Wages"
let heldKey = "Box 2 · Federal withholding"

let taxYears = (2000...2026).reversed().map { String($0) }
struct StateEntry: Identifiable, Equatable {
    let id = UUID()
    var code = ""
    var amount = ""
}

struct Attachment: Identifiable, Equatable {
    let id = UUID()
    var kind: String
    var values: [String:String]
    var original = ""
    var summary = ""
    var included = true
    var duplicate = false
    var number = 0
    var year = ""
    var states:[StateEntry] = []
    var supportsState:Bool { property || kind == "W-2" || kind == "1099-INT" }
    var property:Bool { kind == "1098" || kind == "Property tax" }

    static func read(_ url: URL, scan: Bool) -> Attachment {
        do {
            let document = try readFile(url,scan:scan)
            let raw = document.text
            guard raw.count <= 100000 else { throw ReaderError.large }
            guard !raw.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { throw ReaderError.empty }
            let fields = try worker(document.request)
            let kind = fields["kind"] ?? "Import failed"
            var amounts: [String:String] = [:]
            if kind == "W-2" {
                amounts = [payKey:fields["wages"] ?? "",heldKey:fields["held"] ?? ""]
            } else if let data = fields["fields"]?.data(using:.utf8) {
                amounts = try JSONDecoder().decode([String:String].self,from:data)
            }
            let rows = (try? JSONDecoder().decode([[String:String]].self,from:Data((fields["states"] ?? "[]").utf8))) ?? []
            return Attachment(kind:kind,values:amounts,original:raw,
                              summary:fields["boxed"] ?? "No fields detected.",
                              included:!amounts.isEmpty,year:fields["year"] ?? "",
                              states:rows.map { StateEntry(code:$0["code"] ?? "",amount:$0["amount"] ?? "") })
        } catch {
            return Attachment(kind:"Import failed",values:[:],
                summary:(error as? ReaderError)?.localizedDescription ?? "Check the file and local worker, then retry.",
                included:false)
        }
    }
}

struct AttachmentEditor: View {
    @Binding var file: Attachment
    let remove: () -> Void
    @State private var retryError = ""
    @State private var retrying = false
    func retry(_ kind:String) {
        let raw = file.original
        retrying = true
        Task {
            defer { retrying = false }
            let response = await Task.detached { try? worker(["document":raw,"formType":kind]) }.value
            guard let data = response, let json = data["fields"]?.data(using:.utf8),
                  let amounts = try? JSONDecoder().decode([String:String].self,from:json) else {
                retryError = "Could not open this form. Check the offline worker."
                return
            }
            file.values = amounts
            file.kind = kind
            file.summary = data["boxed"] ?? ""
            if file.year.isEmpty { file.year = data["year"] ?? "" }
            file.included = false
            retryError = "Verify the fields and tax year, then select Include."
        }
    }
    var body: some View {
        VStack(alignment:.leading,spacing:10) {
            HStack {
                Text("File \(file.number) · \(file.kind)").font(.headline)
                Spacer()
                if !file.values.isEmpty { Toggle("Include",isOn:$file.included) }
                Button("Remove",action:remove)
            }
            if file.values.isEmpty && !file.original.isEmpty {
                HStack {
                    Button("Read as 1099-B") { retry("1099-B") }
                    Menu("Other 1099 types") {
                        ForEach(["1099-INT","1099-DIV","1099-R","1099-NEC","1099-MISC","1099-G","1099-K"],id:\.self) { kind in
                            Button(kind) { retry(kind) }
                        }
                    }.frame(width:170)
                }.disabled(retrying)
            }
            if !retryError.isEmpty { Text(retryError) }
            if file.kind == "1099-B" || file.kind == "Consolidated 1099" {
                Text("Verify annual totals against the broker summary. Do not add proceeds to wages. Enter a reported loss with a minus sign.").foregroundStyle(.secondary)
            }
            if !file.values.isEmpty {
                Picker("Document year",selection:$file.year) {
                    Text("Verify year").tag("")
                    ForEach(taxYears,id:\.self) { Text($0).tag($0) }
                }.frame(width:230)
                if file.year.isEmpty {
                    Text("No reliable year detected. Excluded until assigned.").foregroundStyle(.orange)
                }
                if file.supportsState {
                    ForEach($file.states) { $row in
                        HStack {
                            Text(file.property ? "Property state" : "Tax state · Box 15")
                            TextField("CA",text:$row.code).frame(width:65)
                            if !file.property {
                                Text("Box 17 · State withholding")
                                TextField("Verify amount",text:$row.amount).frame(width:145)
                            }
                            Button("Remove state") { [id=row.id] in file.states.removeAll { $0.id == id } }
                        }
                    }
                    if !file.property || file.states.isEmpty {
                        Button(file.states.isEmpty ? "State unconfirmed · Add state" : "Add another state") {
                            file.states.append(StateEntry())
                        }
                    }
                }
            }
            if file.duplicate {
                Text("Possible duplicate. Include only if this is a separate record.").foregroundStyle(.orange)
            }
            if file.values.isEmpty || file.values.values.allSatisfy({ $0.isEmpty }) {
                Text(file.summary).foregroundStyle(.secondary)
            } else {
                DisclosureGroup("Original extracted amounts") {
                    Text(verbatim:file.summary).frame(maxWidth:.infinity,alignment:.leading)
                }
            }
            LazyVGrid(columns:[GridItem(.flexible()),GridItem(.flexible())],spacing:10) {
                ForEach(file.values.keys.sorted(),id:\.self) { key in
                    VStack(alignment:.leading) {
                        Text(key).font(.callout)
                        TextField(file.kind == "W-2" ? "Needed for estimate" : "Omit",text:Binding(get:{ file.values[key] ?? "" },set:{file.values[key] = $0}))
                    }
                }
            }
            if !file.original.isEmpty {
                DisclosureGroup("Reveal original · Unmasked personal information") {
                    ScrollView {
                        Text(verbatim:file.original).font(.system(size:13,design:.monospaced))
                            .textSelection(.enabled).frame(maxWidth:.infinity,alignment:.leading)
                    }.frame(height:160)
                }
            }
        }.padding(12).background(Color.secondary.opacity(0.07),in:RoundedRectangle(cornerRadius:10))
    }
}

func parsedAmount(_ input:String) -> Decimal? {
    var raw = input.trimmingCharacters(in:.whitespacesAndNewlines)
    if raw.hasPrefix("$") {
        raw = String(raw.dropFirst()).trimmingCharacters(in:.whitespaces)
    }
    guard raw.range(of:#"^(?:[0-9]{1,7}|[0-9]{1,3}(?:,[0-9]{3}){1,2})(?:\.[0-9]{1,2})?$"#,options:.regularExpression) != nil,
          let value = Decimal(string:raw.replacingOccurrences(of:",",with:""),locale:Locale(identifier:"en_US_POSIX")),
          value < 10000000 else { return nil }
    return value
}

struct AmountRepair: View {
    @Binding var file: Attachment
    let key: String
    @State private var correction = ""
    var body: some View {
        let old = file.values[key] ?? ""
        let reason = file.summary.contains(key + ": Conflicting") ? "Conflicting amounts" :
            (old.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty ? "Missing amount" : "Invalid format")
        VStack(alignment:.leading,spacing:8) {
            Label("File \(file.number) · \(key) · \(reason)",systemImage:"exclamationmark.triangle.fill").font(.headline)
            let prefix = key == payKey ? "Box 1 candidates" : "Box 2 candidates"
            if let line = file.summary.split(separator:"\n").first(where:{ $0.hasPrefix(prefix) }) {
                Text(String(line)).monospacedDigit().textSelection(.enabled)
            }
            Text(key == payKey ? "Enter Box 1 from this W-2 only. Leave the other forms unchanged." :
                 "Enter Box 2 from this W-2 only. Use 0 if you verified there was no federal withholding.")
            HStack {
                TextField("Amount, e.g. 12,345.67",text:$correction)
                Button("Apply to file \(file.number)") {
                    if let amount = parsedAmount(correction) {
                        file.values[key] = NSDecimalNumber(decimal:amount).stringValue
                    }
                }.disabled(parsedAmount(correction) == nil)
            }
        }.padding(12).background(Color.orange.opacity(0.12),in:RoundedRectangle(cornerRadius:10))
    }
}

struct FormData: Equatable {
    var extras:[Attachment] = []
    var year = "2026", status = "Single", wages = "", held = ""
    var rounded = true
    var shareStates = false
    var incomeOnly = true
    var groups:[String] { Array(Set(extras.map { $0.year })).sorted(by:>) }
    var active:[Attachment] { extras.filter { $0.included && $0.year == year } }
    var selectedW2:[Attachment] { active.filter { $0.kind == "W-2" } }
    mutating func add(_ incoming:Attachment) {
        var file = incoming
        file.number = (extras.last?.number ?? 0)+1
        if !file.values.isEmpty && extras.contains(where:{
            $0.year == file.year && $0.kind == file.kind && ((!file.original.isEmpty && $0.original == file.original) ||
                ($0.values == file.values && file.values.values.contains(where:{ !$0.isEmpty })))
        }) {
            file.duplicate = true
            file.included = false
        }
        extras.append(file)
    }
    func problems(_ key:String) -> [String] {
        selectedW2.filter { parsedAmount($0.values[key] ?? "") == nil }.map { "File \($0.number)" }
    }
    var issues:[String] {
        [payKey,heldKey].flatMap { key in problems(key).map { $0 + " · " + key } }
    }
    func total(_ key:String) -> String? {
        var sum = Decimal.zero
        for file in selectedW2 {
            guard let value = parsedAmount(file.values[key] ?? "") else { return nil }
            sum += value
        }
        return NSDecimalNumber(decimal:sum).stringValue
    }
    func calculate(review: Bool = false) throws -> [String:String] {
        let docs: [[String:Any]] = active.filter { $0.included && $0.kind != "W-2" && !$0.values.isEmpty }
            .map { ["kind":$0.kind,"values":$0.values] }
        var pay = wages, tax = held
        if !selectedW2.isEmpty {
            pay = total(payKey) ?? ""
            tax = total(heldKey) ?? ""
        }
        let stateRows = active.flatMap { file in
            file.states.map { row in
                ["code":row.code,"kind":file.kind,"amount":file.property ? (file.values[file.kind == "1098" ? "Property tax paid" : "Tax paid"] ?? "") : row.amount]
            }
        }
        return try worker(["incomeOnly":incomeOnly,"hasW2":!selectedW2.isEmpty,"states":stateRows,"shareStates":shareStates,"extras":docs,"year":year,"status":status,"wages":pay,"held":tax,"rounded":rounded,"review":review])
    }
}

struct RefundView: View {
    @State var form = FormData()
    @State var result = [String:String]()
    @State var review = false
    @State var busy = false
    @State var asking = false
    @State var message = ""
    @State var importNote = ""
    @State var manual: [String:[String]] = [:]
    let accent = Color(red:0.05,green:0.48,blue:0.38)
    func reset() { result = [:]; review = false; message = "" }
    func loadFile(scan: Bool = false) {
        let dialog = NSOpenPanel()
        dialog.allowedContentTypes = [.pdf,.plainText,.jpeg,.png,.heic]
        dialog.allowsMultipleSelection = true
        guard dialog.runModal() == .OK else { return }
        let files = dialog.urls
        reset()
        busy = true
        Task {
            defer { busy = false }
            var skipped = 0
            for (index,url) in files.enumerated() {
                importNote = "Reading file \(index+1) of \(files.count)…"
                let item = await Task.detached { Attachment.read(url,scan:scan) }.value
                form.add(item)
                if form.extras.last?.included == false { skipped += 1 }
            }
            if form.active.isEmpty && form.wages.isEmpty && form.held.isEmpty,
               let latest = form.groups.first(where:{ !$0.isEmpty }) { form.year = latest }
            importNote = "Processed \(files.count) files · \(skipped) excluded from this batch. Check for duplicates and missing amounts."
        }
    }
    var body: some View {
        ScrollView {
        VStack(alignment:.leading,spacing:16) {
            HStack {
                Label(offlineContainer ? "Private refund · Offline container" : "Private refund estimate",systemImage:"lock.shield.fill").font(.title.bold())
                Spacer()
                Button("Clear") { manual = [:]; form = FormData(year:form.year); importNote = ""; reset() }
            }
            Text("Select multiple files with Command or Shift. Use one form per file, even across multiple tax years.").foregroundStyle(.secondary)
            HStack(spacing:16) {
                Picker("Summary year",selection:$form.year) { ForEach(taxYears,id:\.self) { Text($0).tag($0) } }.frame(width:185)
                Picker("Filing status",selection:$form.status) {
                    ForEach(["Single","Married filing jointly","Married filing separately","Head of household"],id:\.self) { Text($0) }
                }
                Button(busy && !asking ? "Reading…" : "Import documents") { loadFile() }
                Button("Import with OCR") { loadFile(scan:true) }
                    .help("Choose the document again to read scanned pages or missing PDF text locally.")
            }
            if !importNote.isEmpty { Text(importNote).foregroundStyle(.secondary) }
            if !form.extras.isEmpty {
                Text("Forms by tax year").font(.headline)
                Text("Choose a summary year above. Confirm the year and tax state on each form. Only W-2 wages and federal withholding affect the estimate.").foregroundStyle(.secondary)
                ForEach(form.groups,id:\.self) { group in
                    HStack {
                        Text(group.isEmpty ? "Needs review" : group).font(.headline)
                        Text("\(form.extras.filter { $0.year == group }.count) files").foregroundStyle(.secondary)
                        Spacer()
                        if !group.isEmpty {
                            Button(group == form.year ? "Selected year" : "View \(group)") { form.year = group }
                                .disabled(group == form.year)
                        }
                    }
                    if group == form.year || group.isEmpty {
                        ForEach($form.extras) { $file in
                            if file.year == group {
                                AttachmentEditor(file:$file) { [id = file.id] in
                                    form.extras.removeAll { $0.id == id }
                                    importNote = ""
                                }
                            }
                        }
                    }
                }
                Text("\(form.year) · \(form.active.count) included forms").font(.headline)
            }
            Text(form.selectedW2.isEmpty ? "Manual W-2 totals · Optional with other forms" : "Combined totals · \(form.selectedW2.count) W-2 forms").font(.headline)
            if !form.selectedW2.isEmpty && (!form.wages.isEmpty || !form.held.isEmpty) {
                Text("Manual totals are ignored while W-2 forms are included.").foregroundStyle(.orange)
            }
            if !form.issues.isEmpty {
                ForEach($form.extras) { $file in
                    if file.included && file.year == form.year && file.kind == "W-2" {
                        ForEach([payKey,heldKey],id:\.self) { key in
                            if parsedAmount(file.values[key] ?? "") == nil {
                                AmountRepair(file:$file,key:key)
                            }
                        }
                    }
                }
            }
            HStack(spacing:18) {
                VStack(alignment:.leading) {
                    Text("Box 1 · Wages")
                    if form.selectedW2.isEmpty { TextField("Annual wages",text:$form.wages) } else { Text(form.total(payKey) ?? form.problems(payKey).joined(separator:", ")).monospacedDigit() }
                }
                VStack(alignment:.leading) {
                    Text("Box 2 · Federal income tax withheld")
                    if form.selectedW2.isEmpty { TextField("Federal withholding",text:$form.held) } else { Text(form.total(heldKey) ?? form.problems(heldKey).joined(separator:", ")).monospacedDigit() }
                }
                Button(form.issues.isEmpty ? "Generate summary" : "Generate partial summary") {
                    reset()
                    do { result = try form.calculate() }
                    catch { message = "Couldn’t start the Python calculator." }
                }.buttonStyle(.borderedProminent).keyboardShortcut(.defaultAction).padding(.top,19)
            }.controlSize(.large)
            if let overview = result["overview"], !overview.isEmpty {
                DisclosureGroup("Private income and withholding · Exact amounts") {
                    Text(verbatim:overview).monospacedDigit().frame(maxWidth:.infinity,alignment:.leading)
                }
            }
            Text(result["private"] ?? result["error"] ?? "Your private estimate will appear here.")
                .frame(maxWidth:.infinity,alignment:.leading).padding().background(accent.opacity(0.10),in:RoundedRectangle(cornerRadius:12))
            Text("Federal wages only, regular standard deduction. Excludes credits, extra deductions, other taxes and state returns.").font(.callout).foregroundStyle(.secondary)
            Divider()
            if let exact = result["exact"] {
                DisclosureGroup("Private totals · Exact amounts") {
                    Text(verbatim:exact).monospacedDigit().frame(maxWidth:.infinity,alignment:.leading)
                }
            }
            Text("Summary to share").font(.title2.bold())
            Text("Totals include nonblank fields on included forms. Check for missing values and overlapping payments.").foregroundStyle(.secondary)
            Toggle("Income and withholding only",isOn:$form.incomeOnly)
            Toggle("Include state names and state breakdown in the shared summary",isOn:$form.shareStates)
            Toggle("Round shared amounts · Nearest $1,000, or $10 for smaller totals",isOn:$form.rounded)
            Text(result["public"] ?? "Generate a summary, then review the figures before copying.")
                .frame(maxWidth:.infinity,minHeight:90,alignment:.topLeading).padding()
                .background(Color(nsColor:.textBackgroundColor),in:RoundedRectangle(cornerRadius:12))
            HStack {
                Toggle("I reviewed the summary",isOn:$review).disabled(result["public"] == nil)
                Spacer()
                Button(asking ? "Checking locally…" : "Ask Qwen locally") {
                    let snapshot = form
                    asking = true
                    busy = true
                    Task {
                        defer { busy = false; asking = false }
                        let response = await Task.detached { try? snapshot.calculate(review:true) }.value
                        result["notes"] = response?["notes"] ?? "Local review unavailable."
                    }
                }.disabled(!review || result["public"] == nil)
                Button("Copy totals only") {
                    guard let text = result["summary"], review else { return }
                    let board = NSPasteboard.general
                    board.prepareForNewContents(with:.currentHostOnly)
                    message = board.setString(text,forType:.string) ? "Totals copied on this Mac. Nothing posted." : "Copy failed."
                }.disabled(!review || result["summary"] == nil)
                Button("Copy with question") {
                    guard let text = result["public"], review else { return }
                    let board = NSPasteboard.general
                    board.prepareForNewContents(with:.currentHostOnly)
                    message = board.setString(text,forType:.string) ? "Copied on this Mac. Nothing posted." : "Copy failed."
                }.disabled(!review || result["public"] == nil)
            }
            if let notes = result["notes"] {
                Text("Qwen3-VL 8B · Local follow-up questions").font(.headline)
                Text(verbatim:notes).frame(maxWidth:.infinity,alignment:.leading)
            }
            Text(message.isEmpty ? "Even rounded amounts can identify you. Local clipboard managers may retain copied text." : message).foregroundStyle(.secondary)
            Spacer(minLength:0)
        }.padding(26)
        }.frame(minWidth:830,minHeight:680).background(Color(nsColor:.windowBackgroundColor)).tint(accent).disabled(busy)
        .onChange(of:form.year) { old,new in
            manual[old] = [form.wages,form.held,form.status]
            let saved = manual[new] ?? ["","","Single"]
            form.wages = saved[0]; form.held = saved[1]; form.status = saved[2]; form.shareStates = false
        }
        .onChange(of:form) { _,_ in reset() }
    }
}

@main struct RefundApp: App {
    init() {
        if CommandLine.arguments.contains("--check") {
            let testFolder = URL(fileURLWithPath:"../.build").appendingPathComponent(UUID().uuidString)
            try! FileManager.default.createDirectory(at:testFolder,withIntermediateDirectories:true)
            var batch = FormData()
            batch.incomeOnly = false
            let fixtures = ["W-2\nBox 1 60000.75\nBox 2 7000.90",nil,
                            "1098\nBox 1 $5300.00","W-2\nBox 1 26122.25\nBox 2 4999.10",
                            "W-2\nBox 1 60000.75\nBox 2 7000.90","Donation receipt\nAmount: $60.00"]
            for (index,contents) in fixtures.enumerated() {
                let path = testFolder.appendingPathComponent("sample-\(index).txt")
                try! contents.map { "Tax year 2026\n"+$0 }?.write(to:path,atomically:true,encoding:.utf8)
                batch.add(Attachment.read(path,scan:false))
            }
            precondition(batch.extras.count == 6 && !batch.extras[1].included && batch.extras[4].duplicate)
            precondition(batch.total(payKey) == "86123" && batch.total(heldKey) == "12000")
            let question = try! batch.calculate()["public"]!
            precondition(question.contains("1098") && question.contains("Charitable receipt") && question.contains("86,000"))
            batch.add(Attachment(kind:"W-2",values:[payKey:"1000",heldKey:"200"],year:"2025",states:[StateEntry(code:"CA",amount:"35")]))
            precondition(batch.total(payKey) == "86123")
            batch.year = "2025"
            let prior = try! batch.calculate()
            precondition(batch.total(payKey) == "1000" && prior["exact"]!.contains("California") && !prior["public"]!.contains("California"))
            let sample = FormData(wages:"86123",held:"12000")
            let values = try! sample.calculate()
            precondition(values["public"]!.contains("86,000"))
            let document = try! readFile(URL(fileURLWithPath:"../.build/test.pdf"))
            let text = document.text
            precondition(text.contains("123.45"))
            let fields = try! worker(document.request)
            precondition(fields["held"] == "123.45" && fields["wages"] == "")
            precondition(!values["public"]!.contains("123.45"))
            var combined = sample
            combined.incomeOnly = false
            let receipt = "Property Tax Statement\nTax paid: $4,250.00\nBalance due: $0.00"
            let data = try! worker(["document":receipt])
            let amounts = try! JSONDecoder().decode([String:String].self,from:Data(data["fields"]!.utf8))
            combined.add(Attachment(kind:data["kind"]!,values:amounts,original:receipt,summary:data["boxed"]!))
            combined.add(Attachment(kind:"W-2",values:[payKey:"60,000.75",heldKey:"7000.90"]))
            combined.add(Attachment(kind:"W-2",values:[payKey:"26122.25",heldKey:"4999.10"]))
            combined.add(Attachment(kind:"W-2",values:combined.extras[1].values))
            for index in combined.extras.indices { combined.extras[index].year = "2026" }
            precondition(combined.selectedW2.count == 2 && combined.total(payKey) == "86123" && combined.total(heldKey) == "12000")
            combined.extras[1].states = [StateEntry(code:"CA",amount:"1200")]
            combined.add(Attachment(kind:"W-2",values:[payKey:"1234",heldKey:"250"],year:"2025"))
            var edited = combined
            edited.extras.remove(at:1)
            precondition(edited.total(payKey) == "26122.25")
            edited.extras[1].values[heldKey] = ""
            precondition(edited.total(heldKey) == nil)
            precondition(edited.issues == ["File 3 · Box 2 · Federal withholding"])
            var repair = combined
            repair.extras[1].values[payKey] = ""
            precondition(repair.issues == ["File 2 · Box 1 · Wages"] && repair.total(heldKey) == "12000")
            let partial = try! repair.calculate()
            precondition(partial["public"]!.contains("Wages — Not available") && partial["public"]!.contains("12,000"))
            precondition(partial["private"]!.contains("Partial summary") && !partial["public"]!.contains("26,123"))
            repair.extras[1].values[payKey] = "$ 60,000.75"
            precondition(repair.issues.isEmpty && repair.total(payKey) == "86123")
            precondition(parsedAmount("123-45-6789") == nil && parsedAmount("1,2") == nil)
            let preview = try! combined.calculate()
            precondition(preview["public"]!.contains("Property tax") && preview["private"]!.contains("W-2 only"))
            repair.extras[1].values[payKey] = ""
            let view = NSHostingView(rootView:RefundView(form:repair,result:partial))
            view.frame = NSRect(x:0,y:0,width:940,height:1860)
            view.layoutSubtreeIfNeeded()
            let bitmap = view.bitmapImageRepForCachingDisplay(in:view.bounds)!
            view.cacheDisplay(in:view.bounds,to:bitmap)
            try! bitmap.representation(using:.png,properties:[:])!.write(to:URL(fileURLWithPath:"../.build/window.png"))
            exit(0)
        }
        NSApplication.shared.setActivationPolicy(.regular)
    }
    var body: some Scene {
        Window("Private Refund",id:"refund") {
            RefundView().onAppear { NSApplication.shared.activate(ignoringOtherApps:true) }
        }.defaultSize(width:940,height:760)
    }
}
