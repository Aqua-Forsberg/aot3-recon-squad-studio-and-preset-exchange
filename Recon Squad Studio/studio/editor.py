"""Recon Squad Studio for AOT3. Standard Windows Python with Tk."""
import os
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter import font
import locations
import studio

BG, PANEL, INK, SOFT, ACCENT, LINE = '#101b26','#1a2a3a','#f0f5f8','#b1c6d6','#78e0c1','#33485c'
TITLE = 'Recon Squad Studio'
class Editor:
    def __init__(self, win):
        self.win, self.project = win, None
        win.title(TITLE + '   /   AOT3   •   1.0')
        win.configure(background=BG)
        win.protocol('WM_DELETE_WINDOW',self.exit)
        win.minsize(890,600)
        self.style=ttk.Style(win)
        self.style.theme_use('clam')
        default=font.nametofont('TkDefaultFont')
        default.configure(family='Segoe UI',size=10)
        win.option_add('*Font',default)
        win.option_add('*Listbox.background',PANEL)
        win.option_add('*Listbox.foreground',INK)
        win.option_add('*Listbox.selectBackground','#315a70')
        st=self.style
        st.configure('.',background=BG,foreground=INK,font=default,borderwidth=0,troughcolor=BG)
        st.configure('Treeview',background=PANEL,foreground=INK,fieldbackground=PANEL,
                     rowheight=default.metrics('linespace')+13,borderwidth=0)
        st.configure('Treeview.Heading',background=LINE,foreground=INK,padding=(7,7),relief='flat')
        st.map('Treeview.Heading',background=[('active',LINE)])
        st.map('Treeview',background=[('selected','#21594f')],foreground=[('selected','white')])
        st.configure('TButton',background=LINE,foreground=INK,padding=(11,8),relief='flat')
        st.map('TButton',background=[('active','#416077')],foreground=[('disabled','#91a3b2')])
        st.configure('Apply.TButton',background=ACCENT,foreground=BG,font=('Segoe UI',10,'bold'))
        st.map('Apply.TButton',background=[('active','#9bf5dd'),('disabled',LINE)])
        for style in ('TCombobox','TEntry'):
            st.configure(style,fieldbackground=PANEL,foreground=INK,background=LINE,arrowcolor=INK,
                         insertcolor=INK,bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,padding=6)
            st.map(style,fieldbackground=[('readonly',PANEL)],foreground=[('readonly',INK)])
        st.configure('TCheckbutton',background=BG,foreground=INK,indicatorbackground=PANEL)
        st.map('TCheckbutton',background=[('active',BG)],foreground=[('disabled',SOFT)],indicatorbackground=[('selected',ACCENT)])
        st.configure('Vertical.TScrollbar',background=LINE,arrowcolor=SOFT)
        st.configure('Soft.TLabel',foreground=SOFT)
        st.configure('Tag.TLabel',foreground=ACCENT,font=('Segoe UI',9,'bold'))
        st.configure('Big.TLabel',font=('Segoe UI',19,'bold'))
        st.configure('Name.TLabel',font=('Segoe UI',13,'bold'))
        self.game=tk.StringVar()
        self.save=tk.StringVar()
        self.search=tk.StringVar()
        self.filter=tk.BooleanVar()
        self.cap=tk.BooleanVar()
        self.message=tk.StringVar(value='Choose the game folder and the save you want to read.')
        self.stats=tk.StringVar()
        self.selected=tk.StringVar(value='Choose a scout')
        self.current=tk.StringVar()
        self.capstatus=tk.StringVar()
        self.unmatched=tk.StringVar()
        f=ttk.Frame(win,padding=(22,16))
        f.pack(fill='both',expand=True)
        f.columnconfigure(0,weight=1)
        f.rowconfigure(2,weight=1)
        h=ttk.Frame(f)
        h.grid(row=0,column=0,sticky='ew',pady=(0,12))
        ttk.Label(h,text=TITLE,style='Big.TLabel').pack(side='left')
        ttk.Label(h,textvariable=self.stats,style='Tag.TLabel').pack(side='right')
        src=ttk.Frame(f)
        src.grid(row=1,column=0,sticky='ew',pady=(0,14))
        src.columnconfigure(1,weight=1)
        games=list(locations.game_folders())
        for parent in Path(__file__).resolve().parents:
            if (parent/'AOT3.exe').is_file():
                games=[parent]+[p for p in games if p!=parent]
                break
        saves=locations.save_folders()
        for i,(label,v,paths) in enumerate([('Game',self.game,games),('Save',self.save,saves)]):
            ttk.Label(src,text=label,style='Soft.TLabel').grid(row=i,column=0,sticky='w',padx=(0,10))
            c=ttk.Combobox(src,textvariable=v,values=[str(p) for p in paths],width=53)
            c.grid(row=i,column=1,sticky='ew',pady=2)
            if paths:c.current(0)
            ttk.Button(src,text='Browse',command=lambda x=v:self.browse(x)).grid(row=i,column=2,padx=7)
        ttk.Button(src,text='Load roster',command=self.load).grid(row=0,column=3,rowspan=2,sticky='nsew',pady=2)
        mid=ttk.Frame(f)
        mid.grid(row=2,column=0,sticky='nsew')
        mid.columnconfigure(0,weight=1)
        mid.rowconfigure(1,weight=1)
        search=ttk.Frame(mid)
        search.grid(row=0,column=0,sticky='ew',pady=(0,9))
        ttk.Label(search,text='Find',style='Soft.TLabel').pack(side='left',padx=(0,8))
        ttk.Entry(search,textvariable=self.search,width=18).pack(side='left',fill='x',expand=True)
        ttk.Checkbutton(search,text='Custom only',variable=self.filter,command=self.populate).pack(side='left',padx=(10,0))
        left=ttk.Frame(mid)
        left.grid(row=1,column=0,sticky='nsew')
        self.table=ttk.Treeview(left,columns=('number','who','look'),show='headings',selectmode='extended',height=10)
        bar=ttk.Scrollbar(left,orient='vertical',command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y')
        self.table.pack(fill='both',expand=True)
        self.table.tag_configure('accent',foreground=ACCENT)
        self.table.tag_configure('alt',background='#1d3042')
        for col,title,w in [('number','ID',54),('who','Scout',205),('look','Appearance',178)]:
            self.table.heading(col,text=title,anchor='w')
            self.table.column(col,width=w,anchor='w',stretch=(col!='number'))
        self.table.bind('<<TreeviewSelect>>',self.focus)
        self.search.trace_add('write',lambda *_:self.populate())
        side=ttk.Frame(mid)
        side.grid(row=0,column=1,rowspan=2,sticky='nsew',padx=(20,0))
        side.columnconfigure(0,weight=1)
        def label(row,text,style='TLabel',pad=5):
            arg={'text':text} if isinstance(text,str) else {'textvariable':text}
            w=ttk.Label(side,style=style,wraplength=329,justify='left',**arg)
            w.grid(row=row,column=0,sticky='ew',pady=(0,pad))
            return w
        label(0,'SELECTED SCOUT','Tag.TLabel')
        label(1,self.selected,'Name.TLabel')
        label(2,self.current,'Soft.TLabel',15)
        label(3,'COPY A SAVED LOOK','Tag.TLabel')
        self.slot=ttk.Combobox(side,state='readonly',width=37)
        self.slot.grid(row=4,column=0,sticky='ew',pady=(0,6))
        self.look_hint=label(5,'','Soft.TLabel',9)
        self.assign_btn=ttk.Button(side,text='Assign copy',command=self.assign)
        self.assign_btn.grid(row=6,column=0,sticky='ew')
        row=ttk.Frame(side)
        row.grid(row=7,column=0,sticky='ew',pady=(6,10))
        self.clear_btn=ttk.Button(row,text='Original look',command=self.remove)
        self.clear_btn.pack(side='left',fill='x',expand=True)
        self.undo_btn=ttk.Button(row,text='Undo',command=self.undo)
        self.undo_btn.pack(side='left',fill='x',expand=True,padx=(6,0))
        self.cap_btn=ttk.Checkbutton(side,text='Install Recon Squad 99',variable=self.cap)
        self.cap_btn.grid(row=8,column=0,sticky='w',pady=(4,4))
        label(9,self.capstatus,'Soft.TLabel',5)
        self.stale=ttk.Button(side,textvariable=self.unmatched,command=self.drop_stale)
        self.stale.grid(row=10,column=0,sticky='ew',pady=(3,0))
        self.stale.grid_remove()
        foot=ttk.Frame(f)
        foot.grid(row=3,column=0,sticky='ew',pady=(15,0))
        foot.columnconfigure(0,weight=1)
        ttk.Label(foot,textvariable=self.message,style='Soft.TLabel',wraplength=475).grid(row=0,column=0,sticky='w')
        self.back=ttk.Button(foot,text='Restore copy…',command=self.restore)
        self.back.grid(row=0,column=1,padx=(8,6))
        self.commit=ttk.Button(foot,text='Apply mod',style='Apply.TButton',command=self.apply)
        self.commit.grid(row=0,column=2)
        self.refresh()
        if games and saves:win.after_idle(self.load)

    def report(self,err):
        messagebox.showerror(TITLE,str(err),parent=self.win)

    def browse(self,var):
        folder=filedialog.askdirectory(parent=self.win,initialdir=var.get() or None)
        if folder:var.set(str(Path(folder)))

    def discard(self):
        p=self.project
        return not p or p.looks==p.initial or messagebox.askyesno(TITLE,'Discard unapplied appearance changes?',parent=self.win)

    def show_loader_status(self):
        missing=studio.missing_loader_parts(self.project.game)
        if missing:
            self.look_hint.configure(text='Mod Loader setup needed. Studio cannot find '+
                ' and '.join(missing)+' beside AOT3.exe.',foreground='#ffd18b')
        else:
            self.look_hint.configure(text='Each scout keeps a copy when you reuse the slot. '
                'Voices and stats stay with the scout.',foreground=SOFT)

    def exit(self):
        if self.discard():self.win.destroy()

    def load(self):
        if not self.discard():return
        try:
            if not self.game.get() or not self.save.get():raise ValueError('Choose both folders first.')
            p=studio.Project(self.game.get(), self.save.get())
            self.project=p
            self.game.set(str(p.game))
            self.save.set(str(p.save))
            self.slot.configure(values=[f'Slot {n}   /   {studio.slot_summary(data)}' for n,data in p.slots.items()])
            self.slot.set('')
            if p.slots:self.slot.current(0)
            self.search.set('')
            self.filter.set(False)
            self.cap.set(False)
            self.cap_btn.state(['disabled'] if p.loader_cap or p.cap is not None else ['!disabled'])
            if p.loader_cap:
                text='A file mod already controls the recruitment cap.'
            elif p.cap is None:text='Raises total recruitment from 50 to 99. Mission party size stays the same.'
            elif studio.sha(p.cap)==studio.CAP_HASH:text='Recon Squad 99 is installed.'
            else:text='Another recruitment archive is present. It will be left alone.'
            self.capstatus.set(text)
            self.show_loader_status()
            if p.looks and studio.plugin_status(p.game)=='outdated':
                self.message.set('Click Apply mod to update the scout appearance plug-in. Your copies will be kept.')
            else:
                self.message.set('Select one or more scouts. Apply mod writes only mod files.' if p.slots else
                                 'Save a look in a numbered slot in the game, then load the roster again.')
            self.refresh()
        except Exception as e:self.report(e)

    def populate(self):
        p=self.project
        if not p:return
        old=self.table.selection()
        pos=self.table.yview()[0]
        self.table.delete(*self.table.get_children())
        term=self.search.get().strip().casefold()
        for r in p.people:
            saved=p.assigned(r)
            if term not in r['label'].casefold() or (self.filter.get() and not saved):continue
            label=f'Slot {saved[1]} copy  ·  Hair {saved[2][0x8f9]}' if saved else 'Original'
            tags=['accent'] if saved else []
            if r['slot']%2:tags.append('alt')
            self.table.insert('', 'end', iid=str(r['serial']), values=(r['serial'],r['name'],label),tags=tags)
        self.table.selection_set([s for s in old if self.table.exists(s)])
        self.table.yview_moveto(pos)
        self.focus()

    def focus(self,*_):
        ids=self.table.selection()
        p=self.project
        self.assign_btn.state(['!disabled'] if ids and p and p.slots else ['disabled'])
        self.clear_btn.state(['!disabled'] if ids and p and any(p.assigned(p.by_id[int(i)]) for i in ids) else ['disabled'])
        if not ids or not p:
            self.selected.set('Choose a scout')
            self.current.set('Use Ctrl or Shift to select several.')
        elif len(ids)>1:
            self.selected.set(f'{len(ids)} scouts')
            self.current.set('Changes apply to the entire selection.')
        else:
            r=p.by_id[int(ids[0])]
            self.selected.set(r['name'])
            saved=p.assigned(r)
            self.current.set(studio.slot_summary(saved[2]) if saved else 'Original appearance')

    def refresh(self):
        p=self.project
        self.undo_btn.state(['!disabled'] if p and p.undo else ['disabled'])
        for btn in (self.back,self.commit):btn.state(['!disabled'] if p else ['disabled'])
        self.focus()
        if not p:return
        n=len(p.unmatched())
        self.stats.set(f'{len(p.people)} scouts     /     {len(p.looks)-n} custom     /     {len(p.slots)} saved looks')
        if n:
            self.unmatched.set(f'Review {n} unmatched copies…')
            self.stale.grid()
        else:self.stale.grid_remove()
        self.populate()

    def change(self,action):
        if not self.project:return
        try:
            action()
            self.refresh()
            self.message.set('Changes staged. Choose Apply mod when ready.' if self.project.looks!=self.project.initial else 'Matches installed appearances.')
        except Exception as e:self.report(e)

    def assign(self):
        def do():
            if self.slot.current()<0:raise ValueError('Choose a saved look.')
            slot=list(self.project.slots)[self.slot.current()]
            self.project.assign([int(s) for s in self.table.selection()],slot)
        self.change(do)

    def remove(self):
        self.change(lambda:self.project.remove([int(s) for s in self.table.selection()]))

    def undo(self):
        def do():
            if self.project.undo:self.project.looks=self.project.undo.pop()
        self.change(do)

    def drop_stale(self):
        serials=', '.join(str(k[0]) for k in sorted(self.project.unmatched()))
        if messagebox.askyesno(TITLE,'These scout IDs do not match this save.\n\n'+serials+
                 '\n\nRemove their copies from the pending mod? If this is the wrong save, choose No and load the correct one.',parent=self.win):
            self.change(self.project.remove_unmatched)

    def restore(self):
        root=self.project.game/studio.CONFIG.parent/'backups'
        path=filedialog.askopenfilename(parent=self.win,title='Choose a previous set of assignments',initialdir=str(root),
                                       filetypes=[('Appearance backups','scouts.bin.bak'),('Scout profiles','*.bin')])
        if path:self.change(lambda:self.project.restore(path))

    def apply(self):
        p=self.project
        if not p:return
        try:
            if Path(self.game.get()).resolve()!=p.game or Path(self.save.get()).resolve()!=p.save:
                raise ValueError('The selected folders changed. Load the roster before applying.')
            if locations.is_running():raise ValueError('Close AOT3 before applying. Your changes are still staged.')
            self.show_loader_status()
            changes=p.plan(self.cap.get())
            if not changes:
                self.message.set('No changes to apply.')
                return
            text=f'Apply to {p.game}\n\n'+'\n'.join(str(f) for f in changes)
            if studio.PLUGIN in changes and changes[studio.PLUGIN][0] is not None:
                text+='\n\nStudio will back up the previous plug-in before updating it.'
            if studio.PLUGIN in changes:
                text+=('\n\nSeparate face materials are experimental. Scouts with the same '
                       'base face as your player may still share the player’s skin texture.')
            text+=f'\n\n{len(p.looks)} custom looks. Save files stay unchanged.'
            if p.unmatched():text+=f'\n{len(p.unmatched())} unmatched copies will be kept.'
            if not messagebox.askokcancel('Apply mod files',text,parent=self.win):return
            backup=p.install(changes)
            self.cap.set(False)
            if studio.CAP in changes:
                self.capstatus.set('Recon Squad 99 is installed.')
                self.cap_btn.state(['disabled'])
            self.refresh()
            self.message.set('Mod applied. Start AOT3 to see the changes.'+(' Previous copies backed up.' if backup else ''))
        except Exception as e:self.report(e)


if __name__=='__main__':
    win=tk.Tk()
    app=Editor(win)
    win.mainloop()

