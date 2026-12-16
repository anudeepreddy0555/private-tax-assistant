import PDFKit
var rect = CGRect(x:0,y:0,width:600,height:800)
let url = URL(fileURLWithPath:"../.build/mapping.pdf")
let pdf = CGContext(url as CFURL,mediaBox:&rect,nil)!
pdf.beginPDFPage(nil)
for (s,x,y) in [("1 Wages, tips, other compensation",120,700),("2 Federal income tax withheld",340,700),("9,000.00",440,682),("82,000.00",220,682),("3 Social security wages",120,655),("4 Social security tax withheld",340,655),("5,500.00",440,637)] {
    let line = CTLineCreateWithAttributedString(NSAttributedString(string:s,attributes:[.font:NSFont.systemFont(ofSize:10)]))
    pdf.textPosition = CGPoint(x:x,y:y)
    CTLineDraw(line,pdf)
}
pdf.endPDFPage()
pdf.closePDF()
let doc = try readFile(url)
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:doc.request))
