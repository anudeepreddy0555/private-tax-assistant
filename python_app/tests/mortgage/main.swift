import PDFKit
var rect = CGRect(x:0,y:0,width:600,height:800)
let url = URL(fileURLWithPath:"../.build/mortgage.pdf")
let pdf = CGContext(url as CFURL,mediaBox:&rect,nil)!
pdf.beginPDFPage(nil)
let entries = [
("Form 1098",30,760),
("1 Mortgage interest received from payer(s)/borrower(s)*",170,705),
("$",170,685),("12,345.67",260,685),
("2 Outstanding mortgage",170,660),("principal",180,649),
("3 Mortgage origination date",340,660),
("01/01/2020",370,628),("$",170,628),("310,000.00",220,628),
("4 Refund of overpaid interest",170,600),("5 Mortgage insurance premiums",340,600),
("$",170,580),("$",340,580),("120.00",390,580),
("6 Points paid on purchase of principal residence",170,555),
("$",170,535),("2,500.00",250,535)]
for (s,x,y) in entries {
    let line = CTLineCreateWithAttributedString(NSAttributedString(string:s,attributes:[.font:NSFont.systemFont(ofSize:10)]))
    pdf.textPosition = CGPoint(x:x,y:y)
    CTLineDraw(line,pdf)
}
pdf.endPDFPage()
pdf.closePDF()
let doc = try readFile(url)
FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject:doc.request))
