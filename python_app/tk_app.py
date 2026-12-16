import tkinter as tk
from tkinter import ttk, filedialog
from pathlib import Path
import subprocess
from refund import report, statuses, tables
from privacy import salaries

root = tk.Tk()
root.title('Private Draft  •  Federal refund')
root.geometry('900x740')
panel = ttk.Frame(root,padding=22)
panel.pack(fill='both',expand=True)
def label(text,size=13):
    item = ttk.Label(panel,text=text,font=('Helvetica',size),wraplength=820,justify='left')
    item.pack(anchor='w',pady=4)
    return item

label('Private refund estimate',23)
label('Enter combined totals from all W-2s, including both spouses for a joint return. No personal identifiers needed.')
row = ttk.Frame(panel)
row.pack(fill='x',pady=10)
year,status,wages,held = [tk.StringVar(value=x) for x in ('2026','Single','','')]
rounded,confirmed = tk.BooleanVar(value=True),tk.BooleanVar()
for col,(title,var,choices) in enumerate(zip(('Tax year','Filing status','Box 1 • Wages','Box 2 • Federal withheld'),(year,status,wages,held),(tuple(tables),statuses,None,None))):
    ttk.Label(row,text=title).grid(row=0,column=col,sticky='w')
    widget = ttk.Combobox(row,values=choices,state='readonly',textvariable=var,width=24 if col else 8) if choices else ttk.Entry(row,textvariable=var,width=18)
    widget.grid(row=1,column=col,padx=(0,10),pady=5)
actions = ttk.Frame(panel)
actions.pack(fill='x')
notice = label('')
local = label('Your private estimate will appear here.',14)
label('Approximation for wage income with the regular standard deduction. Excludes credits, extra deductions, other taxes, state returns and special filing rules. Use annual totals.',12)
ttk.Separator(panel).pack(fill='x',pady=10)
label('Question to share',19)
ttk.Checkbutton(panel,text='Round public amounts to the nearest $1,000 (recommended)',variable=rounded).pack(anchor='w')
preview = tk.Text(panel,height=8,wrap='word',font=('Helvetica',14),padx=10,pady=10,state='disabled',exportselection=False)
preview.pack(fill='both',expand=True,pady=8)
label('The question includes filing status and financial amounts. Even rounded values may identify you. Copying uses the system clipboard, which may sync across devices.',12)
def invalidate(*args):
    confirmed.set(False)
    copy.configure(state='disabled')
    preview.configure(state='normal')
    preview.delete('1.0','end')
    preview.configure(state='disabled')
    notice.configure(text='')
    local.configure(text='Calculate to refresh the estimate and sharing preview.')
def calculate():
    invalidate()
    try:
        private,public = report(year.get(),status.get(),wages.get(),held.get(),rounded.get())
    except ValueError as error:
        notice.configure(text=str(error))
        return
    local.configure(text=private)
    preview.configure(state='normal')
    preview.insert('1.0',public)
    preview.configure(state='disabled')
    notice.configure(text='Verify both amounts against the form before sharing.')
def load():
    path = filedialog.askopenfilename(filetypes=[('W-2 files','*.pdf *.txt *.jpg *.jpeg *.png *.heic')])
    if not path: return
    wages.set('')
    held.set('')
    try:
        raw = subprocess.run([str(Path(__file__).with_name('reader')),path],capture_output=True,check=True,timeout=45).stdout.decode()
        import re
        amounts = salaries(raw)
        taxes = re.findall(r'(?i)(?:federal\s+income\s+tax\s+withheld|box\s*2\b)[\s:=]*\$?([0-9][0-9,]*(?:\.[0-9]{2})?)(?=\s|$)',raw)
        if len(amounts)==1: wages.set(amounts[0])
        if len(set(taxes))==1: held.set(taxes[0])
        notice.configure(text='Check suggested values carefully. Type missing or incorrect totals before calculating.')
    except (OSError,subprocess.SubprocessError,UnicodeError):
        notice.configure(text='Local extraction failed. Enter Box 1 and Box 2 manually.')
def copy_question():
    if confirmed.get() and preview.get('1.0','end-1c'):
        root.clipboard_clear()
        root.clipboard_append(preview.get('1.0','end-1c'))
        notice.configure(text='Question copied. Nothing posted.')
def clear():
    wages.set(''); held.set(''); rounded.set(True); status.set('Single'); year.set('2026')
for title,fn in [('Calculate and preview',calculate),('Import one W-2 locally',load),('Clear',clear)]:
    ttk.Button(actions,text=title,command=fn).pack(side='left',padx=3)
bottom = ttk.Frame(panel)
bottom.pack(fill='x')
ttk.Checkbutton(bottom,text='I reviewed the question and amounts',variable=confirmed,command=lambda:copy.configure(state='normal' if confirmed.get() and preview.get('1.0','end-1c') else 'disabled')).pack(side='left')
copy = ttk.Button(bottom,text='Copy question only',command=copy_question,state='disabled')
copy.pack(side='right')
for var in (wages,held,year,status,rounded): var.trace_add('write',invalidate)
root.mainloop()
