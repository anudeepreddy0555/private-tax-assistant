import PDFKit
var rect = CGRect(x:0,y:0,width:600,height:800)
let url = URL(fileURLWithPath:"../.build/broker.pdf")
let pdf = CGContext(url as CFURL,mediaBox:&rect,nil)!
pdf.beginPDFPage(nil)
let entries = [
("2025 TAX REPORTING STATEMENT",30,770),
("Form 1099-DIV",30,740),("1a Total ordinary dividends $210.00",30,720),
("Form 1099-B",30,680),("Proceeds",130,650),("Cost basis",220,650),
("Wash sale loss disallowed",300,650),("Net gain or loss",450,650),
("Grand total",30,625),("$5,100.00",130,625),("$5,300.00",220,625),
("$25.00",300,625),("($175.00)",450,625)]
for (s,x,y) in entries {
    let line = CTLineCreateWithAttributedString(NSAttributedString(string:s,attributes:[.font:NSFont.systemFont(ofSize:10)]))
    pdf.textPosition = CGPoint(x:x,y:y)
    CTLineDraw(line,pdf)
}
pdf.endPDFPage()
pdf.closePDF()
let doc = try readFile(url)
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:doc.request))
