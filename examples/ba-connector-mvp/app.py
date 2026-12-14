"""Offline BA Lab mini-wizard; python -B app.py [--reviewer|--demo|--smoke-gui]."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile
from connector import Adapter, CASES, Ledger, ROOT, TEMPLATE, VERSION, sha

LABELS = {'draft':'Черновик','in_review':'Ожидает независимого ревью','review_pass':'Ревью пройдено (не приёмка)','changes_requested':'Возвращено на доработку'}

def describe(row):
    d = json.loads(row['draft'])
    m = json.loads(row['manifest'])
    data = d['sources']
    lines = [d['note'], '', 'Шаблон: '+d['template'], 'Версия приложения: '+m['package_version'],
             'Реестр: '+data['registry']['source']+' · '+data['registry']['version'],
             'SHA-256 реестра: '+data['registry']['sha256'], '']
    for x in data['documents']:
        lines.append(('Найден: ' if x['exists'] else 'Не найден: ')+x['source'])
        if x['exists']: lines.append('SHA-256 источника: '+x['sha256'])
    lines.extend(['','SHA-256 черновика: '+m['draft_sha256'], 'SHA-256 манифеста: '+sha(row['manifest']), '', 'История:'])
    lines.extend('%s · %s · %s UTC' % (LABELS[h['state']],h['actor'],h['ts']) for h in row['history'])
    return '\n'.join(lines)

def export(row, path):
    Ledger.verify(row['draft'],row['manifest'])
    with zipfile.ZipFile(path, 'x') as out:
        out.writestr('draft.json',row['draft'])
        out.writestr('manifest.json',row['manifest'])

def demo(base, db):
    ledger = Ledger(db,Adapter(base))
    run, new = ledger.create('analyst-demo',TEMPLATE,'TEST-01')
    row = ledger.get('analyst-demo',run)
    if row['state'] == 'draft':
        ledger.submit('analyst-demo',run)
    row = Ledger(db,Adapter(base)).get('reviewer-demo',run)
    print(json.dumps({'run_id':run,'created':new,'state':row['state'],'manifest_sha256':sha(row['manifest']),
        'missing':json.loads(row['draft'])['missing'],'next':'independent review, not run'},ensure_ascii=True))

def gui(ledger, reviewer=False, smoke=False):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    actor = 'reviewer-demo' if reviewer else 'analyst-demo'
    root = tk.Tk()
    root.title('BA Lab · Проверка комплекта')
    root.geometry('840x670')
    root.minsize(700,600)
    root.configure(background='#f0f4f8')
    skin=ttk.Style(root); skin.theme_use('clam')
    skin.configure('Page.TFrame',background='#f0f4f8')
    skin.configure('Header.TLabel',background='#f0f4f8',foreground='#173450',font=('Segoe UI',20,'bold'))
    skin.configure('Lead.TLabel',background='#f0f4f8',foreground='#356078',font=('Segoe UI',11))
    skin.configure('Steps.TLabel',background='#f0f4f8',foreground='#23344a',font=('Segoe UI',10))
    skin.configure('Accent.TButton',background='#006877',foreground='white',font=('Segoe UI',10,'bold'),padding=7)
    box=ttk.Frame(root,style='Page.TFrame',padding=20); box.pack(fill='both',expand=True)
    ttk.Label(box,text='BA Lab  /  Проверка комплекта',style='Header.TLabel').pack(anchor='w')
    lead = 'Режим проверяющего · учебная роль' if reviewer else 'Режим аналитика · только синтетические данные'
    ttk.Label(box,text=lead+' · '+VERSION,style='Lead.TLabel').pack(anchor='w',pady=(4,14))
    ttk.Label(box,text='1  Выбрать шаблон    2  Сверить источники    3  Передать на ревью',style='Steps.TLabel').pack(anchor='w',pady=(0,8))
    actions=ttk.Frame(box,style='Page.TFrame'); actions.pack(fill='x',pady=4)
    current=[None]
    runs=tk.StringVar()
    case=tk.StringVar(value=CASES[0])
    tpl=tk.StringVar(value='Проверить комплект заявки')
    status=tk.StringVar(value='Нет выбранного запуска.')
    ttk.Label(box,text='Результат и доказательства',style='Lead.TLabel').pack(anchor='w',pady=(16,4))
    pane=ttk.Frame(box); pane.pack(fill='both',expand=True)
    details=tk.Text(pane,wrap='word',font=('Consolas',10),padx=12,pady=10,background='white',foreground='#173450',state='disabled')
    scrollbar=ttk.Scrollbar(pane,command=details.yview)
    details.configure(yscrollcommand=scrollbar.set)
    details.pack(side='left',fill='both',expand=True); scrollbar.pack(side='right',fill='y')
    ttk.Label(box,textvariable=status,style='Lead.TLabel').pack(anchor='w',pady=(6,0))
    second=ttk.Frame(box,style='Page.TFrame'); second.pack(fill='x',pady=(8,0))
    history=ttk.Combobox(second,textvariable=runs,state='readonly',width=46); history.pack(side='left')
    buttons=ttk.Frame(box,style='Page.TFrame'); buttons.pack(fill='x',pady=(8,0))
    def refresh():
        history['values'] = [str(x['id'])+' · '+x['case_id']+' · '+LABELS[x['state']] for x in ledger.list(actor)]
    def show(run):
        row=ledger.get(actor,run); current[0]=row
        status.set(f"Запуск #{run} · "+LABELS[row['state']])
        details.configure(state='normal'); details.delete('1.0','end'); details.insert('1.0',describe(row)); details.configure(state='disabled')
        if not reviewer: send.configure(state='normal' if row['state']=='draft' else 'disabled')
        refresh()
    def guarded(fn):
        def wrapped(*_):
            try: return fn()
            except (ValueError,OSError) as exc: messagebox.showwarning('Операция не выполнена',str(exc),parent=root)
        return wrapped
    @guarded
    def from_history():
        if runs.get(): show(int(runs.get().split(' · ')[0]))
    history.bind('<<ComboboxSelected>>',from_history)
    ttk.Button(second,text='Обновить список',command=guarded(refresh)).pack(side='left',padx=5)
    @guarded
    def save():
        if current[0] is None: return
        selected=filedialog.asksaveasfilename(defaultextension='.zip',filetypes=[('ZIP','*.zip')],parent=root)
        if selected: export(current[0],Path(selected)); status.set('ZIP с черновиком и манифестом сохранён.')
    ttk.Button(buttons,text='Сохранить ZIP',command=save).pack(side='right')
    if not reviewer:
        ttk.Combobox(actions,textvariable=tpl,values=('Проверить комплект заявки',),state='readonly',width=30).pack(side='left')
        ttk.Combobox(actions,textvariable=case,values=CASES,state='readonly',width=11).pack(side='left',padx=10)
        @guarded
        def create():
            run,_=ledger.create(actor,TEMPLATE,case.get()); show(run)
        @guarded
        def submit():
            if current[0] is not None:
                run=current[0]['id']; ledger.submit(actor,run); show(run)
        create_button=ttk.Button(actions,text='Сформировать черновик',command=create,style='Accent.TButton'); create_button.pack(side='left')
        send=ttk.Button(buttons,text='Передать на независимое ревью',command=submit,state='disabled')
        send.pack(side='left')
    else:
        response=tk.StringVar()
        ttk.Label(actions,text='Обоснование ревью:').pack(side='left')
        ttk.Entry(actions,textvariable=response,width=49).pack(side='left',padx=6)
        @guarded
        def decide(verdict):
            row=current[0]
            if row:
                ledger.review(actor,row['id'],sha(row['manifest']),verdict,response.get()); show(row['id'])
        ttk.Button(buttons,text='Ревью пройдено',command=lambda:decide('review_pass')).pack(side='left')
        ttk.Button(buttons,text='Вернуть',command=lambda:decide('changes_requested')).pack(side='left',padx=5)
    refresh()
    if smoke:
        root.update_idletasks()
        create_button.invoke()
        assert current[0] is not None and current[0]['state']=='draft'
        send.invoke()
        assert current[0]['state']=='in_review'
        root.destroy()
        print('GUI_SMOKE_PASS')
    else:
        root.mainloop()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--reviewer',action='store_true'); modes.add_argument('--demo',action='store_true'); modes.add_argument('--smoke-gui',action='store_true')
    parser.add_argument('--db',type=Path,help='Separate local SQLite history')
    args=parser.parse_args()
    base=ROOT/'fixtures'
    if args.demo or args.smoke_gui:
        with tempfile.TemporaryDirectory() as temp:
            db=Path(temp)/'demo.sqlite'
            if args.demo: demo(base,db)
            else: gui(Ledger(db,Adapter(base)),smoke=True)
    else:
        gui(Ledger(args.db or ROOT/'demo.sqlite',Adapter(base)),args.reviewer)

if __name__ == '__main__': main()
