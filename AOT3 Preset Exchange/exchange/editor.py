"""Standalone Windows AOT3 preset exchange."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter import font
import locations
import exchange

BG, PANEL, INK, SOFT, ACCENT, LINE = '#101b26','#1a2a3a','#f0f5f8','#b1c6d6','#88cff9','#33485c'
TITLE = 'Preset Exchange'
DEFAULT_HINT = 'The active player is export only. Imports back up the appearance file before writing.'
DEMO_HINT = 'Export a look here, then open a full game save to import it. Demo saves stay unchanged.'


def demo_game(folder):
    p=Path(str(folder).strip().strip('"'))
    if p.name.casefold()=='aot3_demo.exe':return True
    return (p/'AOT3_Demo.exe').is_file() and not (p/'AOT3.exe').is_file()


class Editor:
    def __init__(self, win):
        self.win, self.data = win, None
        win.title(TITLE + '   /   AOT3   •   1.0.1')
        win.configure(background=BG)
        win.protocol('WM_DELETE_WINDOW',win.destroy)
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
        self.stats=tk.StringVar(value='AOT3    /    CHARACTER PRESETS')
        self.status=tk.StringVar(value='Choose AOT3.exe or AOT3_Demo.exe and the save folder to read.')
        self.hint=tk.StringVar(value=DEFAULT_HINT)
        self.selected=tk.StringVar(value='Choose a look')
        self.current=tk.StringVar()
        self.pending=None
        self.incoming=tk.StringVar(value='Open a friend’s .aot3look file to preview it.')
        self.files=[]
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
            if (parent/'AOT3.exe').is_file() or (parent/'AOT3_Demo.exe').is_file():
                games=[parent]+[p for p in games if p!=parent]
                break
        games.sort(key=demo_game)
        saves=locations.save_folders()
        self.games=games
        self.saves=saves
        self.switch=ttk.Button(h,command=self.switch_edition)
        if games and any(locations.is_demo_save(p) for p in saves) and any(not locations.is_demo_save(p) for p in saves):
            self.switch.pack(side='left',padx=(18,0))
        for i,(label,v,paths) in enumerate([('Game',self.game,games),('Save',self.save,saves)]):
            ttk.Label(src,text=label,style='Soft.TLabel').grid(row=i,column=0,sticky='w',padx=(0,10))
            c=ttk.Combobox(src,textvariable=v,values=[str(p) for p in paths],width=47)
            c.grid(row=i,column=1,sticky='ew',pady=2)
            if paths:c.current(0)
            if i==0:
                c.bind('<<ComboboxSelected>>',self.match_save)
                self.exe_btn=ttk.Button(src,text='EXE…',command=self.browse_exe)
                self.exe_btn.grid(row=0,column=2,padx=(7,4),sticky='ew')
                ttk.Button(src,text='Folder…',command=lambda:self.browse(self.game)).grid(row=0,column=3,padx=(0,7),sticky='ew')
            else:
                ttk.Button(src,text='Browse…',command=lambda:self.browse(self.save)).grid(row=1,column=2,columnspan=2,padx=7,sticky='ew')
        self.match_save()
        ttk.Button(src,text='Load save',command=self.load).grid(row=0,column=4,rowspan=2,sticky='nsew',pady=2)
        mid=ttk.Frame(f)
        mid.grid(row=2,column=0,sticky='nsew')
        mid.columnconfigure(0,weight=1)
        mid.rowconfigure(0,weight=1)
        holder=ttk.Frame(mid)
        holder.grid(row=0,column=0,sticky='nsew')
        self.table=ttk.Treeview(holder,columns=('n','body','hair','voice','extra'),show='headings',selectmode='browse',height=11)
        bar=ttk.Scrollbar(holder,orient='vertical',command=self.table.yview)
        self.table.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y')
        self.table.pack(fill='both',expand=True)
        for k,title,width in [('n','Slot',99),('body','Body',87),('hair','Hair',61),('voice','Voice',68),('extra','Accessories',109)]:
            self.table.heading(k,text=title,anchor='w')
            self.table.column(k,width=width,anchor='w')
        self.table.tag_configure('alt',background='#1d3042')
        self.table.tag_configure('empty',foreground=SOFT)
        self.table.tag_configure('active',foreground=ACCENT)
        self.table.bind('<<TreeviewSelect>>',self.focus)
        side=ttk.Frame(mid)
        side.grid(row=0,column=1,sticky='nsew',padx=(20,0))
        side.columnconfigure(0,weight=1)
        def label(y,text,style='TLabel',gap=6):
            args={'text':text} if isinstance(text,str) else {'textvariable':text}
            w=ttk.Label(side,style=style,wraplength=310,justify='left',**args)
            w.grid(row=y,column=0,sticky='ew',pady=(0,gap))
        label(0,'YOUR SELECTION','Tag.TLabel')
        label(1,self.selected,'Name.TLabel')
        label(2,self.current,'Soft.TLabel',9)
        self.export_btn=ttk.Button(side,text='Export selected look…',command=self.export)
        self.export_btn.grid(row=3,column=0,sticky='ew',pady=(0,22))
        label(4,'INCOMING PRESET','Tag.TLabel')
        self.open_btn=ttk.Button(side,text='Open .aot3look…',command=self.preview)
        self.open_btn.grid(row=5,column=0,sticky='ew',pady=(0,8))
        label(6,self.incoming,'TLabel',10)
        self.import_btn=ttk.Button(side,text='Import into selected slot',style='Apply.TButton',command=self.apply)
        self.import_btn.grid(row=7,column=0,sticky='ew',pady=(0,7))
        label(8,self.hint,'Soft.TLabel')
        foot=ttk.Frame(f)
        foot.grid(row=3,column=0,sticky='ew',pady=(16,0))
        foot.columnconfigure(0,weight=1)
        ttk.Label(foot,textvariable=self.status,style='Soft.TLabel',wraplength=450).grid(row=0,column=0,sticky='w')
        self.history=ttk.Combobox(foot,state='readonly',width=30)
        self.history.grid(row=0,column=1,sticky='e',padx=(8,5))
        self.back=ttk.Button(foot,text='Restore slot…',command=self.restore)
        self.back.grid(row=0,column=2)
        self.focus()
        self.reload_history()
        self.game.trace_add('write',self.game_changed)
        self.save.trace_add('write',self.paths_changed)
        if self.game.get() and self.save.get():win.after_idle(self.load)

    def report(self,err):
        messagebox.showerror(TITLE,str(err),parent=self.win)

    def browse(self,var):
        start=var.get()
        if var is self.game and Path(start).suffix.casefold()=='.exe':start=str(Path(start).parent)
        folder=filedialog.askdirectory(parent=self.win,initialdir=start or None)
        if folder:
            var.set(str(Path(folder)))
            if var is self.game:self.match_save()

    def browse_exe(self):
        start=self.game.get()
        if Path(start).suffix.casefold()=='.exe':start=str(Path(start).parent)
        exe=filedialog.askopenfilename(parent=self.win,title='Choose AOT3.exe or AOT3_Demo.exe',
            initialdir=start or None,filetypes=[('AOT3 game',('AOT3.exe','AOT3_Demo.exe')),('Executables','*.exe')])
        if exe:
            self.game.set(str(Path(exe)))
            self.match_save()

    def match_save(self,*args):
        if self.game.get():
            demo=demo_game(self.game.get())
            if not self.save.get() or locations.is_demo_save(self.save.get())!=demo:
                match=next((p for p in self.saves if locations.is_demo_save(p)==demo),None)
                if match:self.save.set(str(match))
                elif demo and self.save.get() in map(str,self.saves):
                    self.save.set('')
        demo=locations.is_demo_save(self.save.get())
        self.switch.configure(text='Load full game save' if demo else 'Load demo save')

    def switch_edition(self):
        demo=not locations.is_demo_save(self.save.get())
        folder=next((p for p in self.saves if locations.is_demo_save(p)==demo),None)
        if not folder:return
        game=next((p for p in self.games if demo_game(p)==demo),self.games[0])
        self.game.set(str(game))
        self.save.set(str(folder))
        self.load()

    def game_changed(self,*args):
        self.paths_changed()
        # A pasted executable bypasses both the picker and ComboboxSelected.
        name=Path(self.game.get().strip().strip('"')).name.casefold()
        if name in ('aot3.exe','aot3_demo.exe'):
            self.match_save()

    def paths_changed(self,*args):
        demo=locations.is_demo_save(self.save.get())
        self.switch.configure(text='Load full game save' if demo else 'Load demo save')
        if self.data is None:return
        self.data=self.pending=None
        self.table.delete(*self.table.get_children())
        self.selected.set('Choose a look')
        self.current.set('')
        self.incoming.set('')
        self.stats.set('AOT3    /    CHARACTER PRESETS')
        self.status.set('Click Load save to read the selected folders.')
        self.focus()
        self.reload_history()

    def check_paths(self):
        if not self.data or exchange.game_directory(self.game.get())!=self.data.game or Path(self.save.get()).resolve()!=self.data.folder:
            raise ValueError('Load the selected save first.')

    def load(self):
        try:
            if self.game.get() and demo_game(self.game.get()) and not self.save.get():
                raise ValueError('Save your character in the demo first, then choose its AUTOSAVE folder.')
            if not self.game.get() or not self.save.get():raise ValueError('Select the game and save folders first.')
            s=exchange.Save(self.game.get(),self.save.get())
            self.game.set(str(s.game))
            self.save.set(str(s.folder))
            self.data=s
            self.pending=None
            self.incoming.set('Import and restore are available in the full game.' if s.export_only else
                              'Open a friend’s .aot3look file to preview it.')
            self.refresh(0)
            self.status.set('Select your player or any filled slot to export a copy.')
        except Exception as e:self.report(e)

    def refresh(self,index):
        self.table.delete(*self.table.get_children())
        looks=self.data.looks
        edition='DEMO    /    EXPORT ONLY    /    ' if self.data.export_only else ''
        self.stats.set(f'{edition}{sum(v is not None for v in looks[1:])} of 10 slots filled   /   {self.data.folder.name}')
        for i,v in enumerate(looks):
            label='Player' if not i else f'Slot {i}'
            tags=['alt'] if i%2 else []
            if not i:tags.append('active')
            if v is None:
                tags.append('empty')
                values=(label,'Empty','','','')
            else:
                values=(label,('Male','Female')[v[0x8f0]],v[0x8f9],v[0x909],sum(x!=255 for x in v[0x911:0x915]))
            self.table.insert('','end',iid=str(i),values=values,tags=tags)
        self.select(index)
        self.reload_history()

    def reload_history(self):
        demo=self.data and self.data.export_only
        self.files=sorted(self.data.backup_dir.glob('*-slot-??/00000003.bin'),reverse=True) if self.data and not demo else []
        names=[]
        for path in self.files:
            n=path.parent.name
            names.append(f'{n[:4]}-{n[4:6]}-{n[6:8]}   {n[9:11]}:{n[11:13]}:{n[13:15]}   /   Slot {n[-2:]}')
        self.history.configure(values=names,state='disabled' if demo else 'readonly')
        self.history.set('')
        if names:self.history.current(0)
        else:self.history.set('Demo • Export only' if demo else 'No backups for this save')
        self.back.state(['!disabled'] if names else ['disabled'])

    def select(self,index):
        self.table.selection_set(str(index))
        self.table.see(str(index))
        self.focus()

    def idx(self):
        ids=self.table.selection()
        return int(ids[0]) if ids else None

    def focus(self,*args):
        i=self.idx()
        v=self.data.looks[i] if i is not None and self.data else None
        self.export_btn.state(['!disabled'] if v else ['disabled'])
        demo=self.data and self.data.export_only
        self.hint.set(DEMO_HINT if demo else DEFAULT_HINT)
        self.open_btn.state(['!disabled'] if self.data and not demo else ['disabled'])
        self.import_btn.state(['!disabled'] if i and self.pending and not demo else ['disabled'])
        self.import_btn.configure(text='Demo • Export only' if demo else
                                  f'Import into slot {i}…' if i else 'Choose slot 1–10 to import')
        if i is not None:
            self.selected.set('Active player' if not i else f'Slot {i}')
            self.current.set(exchange.describe(v))

    def export(self):
        try:
            self.check_paths()
            i=self.idx()
            dest=filedialog.asksaveasfilename(title='Export a copy to a new file',parent=self.win,
                filetypes=[('Character preset','*.aot3look')],defaultextension='.aot3look',
                initialfile=('Player' if not i else f'Preset-{i}')+'.aot3look',confirmoverwrite=False)
            if dest:
                self.data.export(i,dest)
                self.status.set(f'Exported {Path(dest).name}. Share just this file.')
        except Exception as e:self.report(e)

    def preview(self):
        try:
            self.check_paths()
            if self.data.export_only:return
            path=filedialog.askopenfilename(parent=self.win,title='Preview character preset',filetypes=[('Character preset','*.aot3look')])
            if not path:return
            self.pending=None
            self.incoming.set('No preset loaded.')
            self.focus()
            blob,desc=self.data.preview(path)
            self.pending=blob
            self.incoming.set(Path(path).name[:38]+'\n'+desc)
            free=next((i for i in range(1,11) if self.data.looks[i] is None),None)
            if free:self.select(free)
            else:self.select(0)
            self.status.set('First empty slot selected. Check the destination before importing.' if free else
                            'All slots are full. Select the preset you want to replace.')
        except Exception as e:self.report(e)

    def apply(self):
        try:
            self.check_paths()
            if self.data.export_only:return
            i=self.idx()
            if not i or not self.pending:return
            exchange.require_closed()
            action='REPLACE the existing preset' if self.data.looks[i] else 'Fill the empty slot'
            text=f'{action} in {self.data.folder.name}, slot {i}?\n\n{self.incoming.get()}\n\nA verified backup will be made first.'
            if not messagebox.askyesno(TITLE,text,parent=self.win,default='no'):return
            self.data.import_copy(i,self.pending)
            self.pending=None
            self.incoming.set('Open another preset to import.')
            self.refresh(i)
            self.status.set(f'Imported into slot {i}. Load this save in Recon Squad Studio to use it.')
        except Exception as e:self.report(e)

    def restore(self):
        try:
            self.check_paths()
            if self.data.export_only:return
            n=self.history.current()
            if n<0:return
            exchange.require_closed()
            path=self.files[n]
            if not messagebox.askyesno(TITLE,'Restore only the indicated slot from this backup?\n\n'+self.history.get()+
                    '\n\nAll other slots will stay as they are.',parent=self.win,default='no'):return
            self.data.restore(path)
            self.refresh(int(path.parent.name[-2:]))
            self.status.set('Slot restored. A backup of its previous state is available.')
        except Exception as e:self.report(e)

if __name__=='__main__':
    win=tk.Tk()
    app=Editor(win)
    win.mainloop()

