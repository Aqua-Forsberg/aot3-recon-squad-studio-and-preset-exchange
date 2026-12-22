"""Recon Squad Studio for AOT3. Portraits use the full Mod Loader runtime."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from tkinter import font
import locations
import studio
import aliases
import cap99

BG, PANEL, INK, SOFT, ACCENT, LINE = '#101b26','#1a2a3a','#f0f5f8','#b1c6d6','#78e0c1','#33485c'
TITLE = 'Recon Squad Studio'
PORTRAIT_RUNTIME = ('Portraits need NumPy and Pillow. Open Studio with the launcher beside '
                    'the full AOT3 Mod Loader installation, including its Python runtime.')


def show_dialog(parent, dialog, first_focus):
    dialog.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - dialog.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - dialog.winfo_reqheight()) // 2
    dialog.geometry(f'+{max(0, x)}+{max(0, y)}')
    dialog.deiconify()
    dialog.grab_set()
    first_focus.focus_set()
    parent.wait_window(dialog)


def portrait_dialog(parent, project, scout, rgba):
    """Try both camera angles without changing the scout until Stage portrait."""
    from PIL import Image, ImageTk
    from portrait_pack import _encode
    serial, name = scout['serial'], project.display_name(scout)
    chosen = None
    alternate = tk.BooleanVar(master=parent, value=project.other_side(scout))
    cape = tk.BooleanVar(master=parent, value=project.show_cape(scout))
    def images(data):
        source = Image.frombytes('RGBA', (256, 256), data)
        # Match the actual game texture compression before displaying HUD size.
        encoded = Image.frombytes('RGBA', (256, 256), _encode(data), 'bcn', (3, 'BC3'))
        small = encoded.resize((80, 80), Image.Resampling.LANCZOS)
        return [ImageTk.PhotoImage(image=im, master=parent) for im in (source, small)]
    photos = images(rgba)
    dialog = tk.Toplevel(parent)
    dialog.withdraw()
    dialog.transient(parent)
    dialog.title('Portrait preview')
    dialog.configure(background=BG)
    dialog.resizable(False, False)
    body = ttk.Frame(dialog, padding=(20, 16))
    body.pack(fill='both', expand=True)
    ttk.Label(body, text=f'SCOUT #{serial}   /   PORTRAIT PREVIEW', style='Tag.TLabel').pack(anchor='w')
    ttk.Label(body, text=name, style='Name.TLabel', wraplength=400).pack(anchor='w', pady=(3, 10))
    panels = ttk.Frame(body)
    panels.pack(fill='x')
    labels = []
    for i, label in enumerate(('Full size  ·  256 px', 'Minimap  ·  80 px')):
        holder = ttk.Frame(panels)
        holder.pack(side='left', padx=(0 if not i else 18, 0), expand=True)
        picture = tk.Label(holder, image=photos[i], bg=PANEL, bd=0, padx=0, pady=0)
        picture.pack()
        labels.append(picture)
        ttk.Label(holder, text=label, style='Soft.TLabel').pack(pady=(5, 0))
    def show_notes():
        notes = project.preview_warnings(scout, other_side=alternate.get(), cape=cape.get())
        if notes:
            notice.configure(text=' '.join(notes), foreground='#ffd18b')
        else:
            notice.configure(text='The scout keeps facing the same way. Lighting and expressions may differ in game.',
                             foreground=SOFT)

    def switch(option):
        dialog.configure(cursor='watch')
        notice.configure(text='Rendering portrait…', foreground=SOFT)
        dialog.update_idletasks()
        try:
            data = project.preview(scout, other_side=alternate.get(), cape=cape.get())
            photos[:] = images(data)
            for label, photo in zip(labels, photos):
                label.configure(image=photo)
        except Exception as error:
            option.set(not option.get())
            messagebox.showerror(TITLE, str(error), parent=dialog)
        finally:
            dialog.configure(cursor='')
            show_notes()

    def stage():
        nonlocal chosen
        chosen = (alternate.get(), cape.get())
        dialog.destroy()

    controls = ttk.Frame(body)
    controls.pack(anchor='w', pady=(12, 4))
    toggle = ttk.Checkbutton(controls, text='Show other side', variable=alternate,
                             command=lambda: switch(alternate))
    toggle.pack(side='left')
    ttk.Checkbutton(controls, text='Show cape', variable=cape,
                    command=lambda: switch(cape)).pack(side='left', padx=(18, 0))
    notice = ttk.Label(body, style='Soft.TLabel', wraplength=395)
    notice.pack(anchor='w', fill='x', pady=(0, 8))
    show_notes()
    ttk.Label(body, wraplength=395,
              text='To use these portraits, choose Automatic portraits and then Apply mod with AOT3 closed.').pack(
                       anchor='w', fill='x', pady=(0, 12))
    buttons = ttk.Frame(body)
    buttons.pack(anchor='e')
    ttk.Button(buttons, text='Cancel', command=dialog.destroy).pack(side='left')
    ttk.Button(buttons, text='Stage portrait', style='Apply.TButton', command=stage).pack(side='left', padx=(6, 0))
    dialog.bind('<Escape>', lambda _: dialog.destroy())
    dialog.bind('<Return>', lambda _: stage())
    show_dialog(parent, dialog, toggle)
    return chosen


def review(parent, text, *, confirm):
    """Keep long lists of per-scout fallback reasons and changed files readable."""
    title = 'Apply mod files' if confirm else 'Portraits'
    if len(text) < 880 and text.count('\n') <= 16:
        if confirm:
            return messagebox.askokcancel(title, text, parent=parent)
        return messagebox.showwarning(title, text, parent=parent)
    approved = False
    dialog = tk.Toplevel(parent)
    dialog.withdraw()
    dialog.transient(parent)
    dialog.title(title)
    dialog.configure(background=BG)
    body = ttk.Frame(dialog, padding=16)
    body.pack(fill='both', expand=True)
    body.columnconfigure(0, weight=1)
    body.rowconfigure(0, weight=1)
    view = tk.Text(body, height=18, width=70, wrap='word', bg=PANEL, fg=INK,
                   font='TkDefaultFont', padx=10, pady=10, bd=0, highlightthickness=0)
    view.grid(row=0, column=0, sticky='nsew')
    scroll = ttk.Scrollbar(body, orient='vertical', command=view.yview)
    scroll.grid(row=0, column=1, sticky='ns')
    view.configure(yscrollcommand=scroll.set)
    view.insert('1.0', text)
    view.configure(state='disabled')

    def approve():
        nonlocal approved
        approved = True
        dialog.destroy()

    buttons = ttk.Frame(body)
    buttons.grid(row=1, column=0, columnspan=2, sticky='e', pady=(12, 0))
    close = ttk.Button(buttons, text='Cancel' if confirm else 'Close', command=dialog.destroy)
    close.pack(side='left')
    if confirm:
        ttk.Button(buttons, text='Apply mod', style='Apply.TButton', command=approve).pack(side='left', padx=(6, 0))
    dialog.bind('<Escape>', lambda _: dialog.destroy())
    show_dialog(parent, dialog, close)
    return approved


def rename_dialog(parent, scout, current):
    """Return edited name parts, an empty tuple to reset, or None to cancel."""
    result = None
    dialog = tk.Toplevel(parent)
    dialog.withdraw()
    dialog.transient(parent)
    dialog.title('Rename scout')
    dialog.resizable(False, False)
    dialog.configure(background=BG)
    body = ttk.Frame(dialog, padding=(20, 18))
    body.pack(fill='both', expand=True)
    ttk.Label(body, text=f"SCOUT #{scout['serial']}   /   ORIGINAL NAME", style='Tag.TLabel').pack(anchor='w')
    ttk.Label(body, text=scout['name'], style='Name.TLabel', wraplength=400).pack(anchor='w', pady=(3, 10))
    given, family = (tk.StringVar(dialog, s) for s in (current or scout['name_parts']))
    fields = []
    for label, variable in (('First name', given), ('Last name (optional)', family)):
        ttk.Label(body, text=label).pack(anchor='w')
        entry = ttk.Entry(body, textvariable=variable, width=40)
        entry.pack(fill='x', pady=(4, 9))
        fields.append(entry)
    hint = ttk.Label(body, style='Soft.TLabel', wraplength=400)
    hint.pack(anchor='w', fill='x')
    ttk.Label(body, style='Soft.TLabel', wraplength=400,
              text='Choose Apply mod in Studio to use this name. Some screens may still show the original name.').pack(
                  anchor='w', fill='x', pady=(5, 14))

    def finish(value):
        nonlocal result
        result = value
        dialog.destroy()

    def validate(*_):
        try:
            parts = aliases.clean(given.get(), family.get())
        except ValueError as exc:
            hint.configure(text=str(exc), foreground='#ffd18b')
            stage.state(['disabled'])
            return None
        hint.configure(text=f'Up to {aliases.MAX_CHARS} characters per field. Short names fit best.', foreground=SOFT)
        stage.state(['!disabled'])
        return parts

    def submit(*_):
        parts = validate()
        if parts:
            finish(parts)

    actions = ttk.Frame(body)
    actions.pack(fill='x')
    reset = ttk.Button(actions, text='Original name', command=lambda: finish(()))
    reset.pack(side='left')
    if not current:
        reset.state(['disabled'])
    stage = ttk.Button(actions, text='Stage name', style='Apply.TButton', command=submit)
    stage.pack(side='right')
    ttk.Button(actions, text='Cancel', command=dialog.destroy).pack(side='right', padx=6)
    for variable in (given, family):
        variable.trace_add('write', validate)
    validate()
    dialog.bind('<Escape>', lambda _: dialog.destroy())
    for entry in fields:
        entry.bind('<Return>', submit)
    fields[0].selection_range(0, 'end')
    show_dialog(parent, dialog, fields[0])
    return result


class Editor:
    def __init__(self, win):
        self.win, self.project = win, None
        win.title(TITLE + '   /   AOT3   •   1.3.5')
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
        self.table=ttk.Treeview(left,columns=('number','who','look'),show='headings',selectmode='extended',height=7)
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
        self.table.bind('<F2>',self.rename)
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
        label(2,self.current,'Soft.TLabel',6)
        self.scout_actions=ttk.Frame(side)
        self.scout_actions.grid(row=3,column=0,sticky='ew',pady=(0,8))
        self.rename_btn=ttk.Button(self.scout_actions,text='Rename…',command=self.rename)
        self.rename_btn.pack(side='left',fill='x',expand=True)
        self.preview_btn=ttk.Button(self.scout_actions,text='Preview portrait…',command=self.preview)
        self.preview_btn.pack(side='left',fill='x',expand=True,padx=(6,0))
        label(4,'COPY A SAVED LOOK','Tag.TLabel')
        self.slot=ttk.Combobox(side,state='readonly',width=37)
        self.slot.grid(row=5,column=0,sticky='ew',pady=(0,6))
        self.look_hint=label(6,'','Soft.TLabel',9)
        self.assign_btn=ttk.Button(side,text='Assign copy',command=self.assign)
        self.assign_btn.grid(row=7,column=0,sticky='ew')
        row=ttk.Frame(side)
        row.grid(row=8,column=0,sticky='ew',pady=(6,10))
        self.clear_btn=ttk.Button(row,text='Original look',command=self.remove)
        self.clear_btn.pack(side='left',fill='x',expand=True)
        self.undo_btn=ttk.Button(row,text='Undo',command=self.undo)
        self.undo_btn.pack(side='left',fill='x',expand=True,padx=(6,0))
        portrait_options=ttk.Frame(mid)
        portrait_options.grid(row=2,column=0,sticky='new',pady=(6,0))
        ttk.Label(portrait_options,text='In-game portraits',style='Soft.TLabel').pack(side='left',padx=(0,8))
        self.portraits_btn=ttk.Combobox(portrait_options,state='readonly',width=28,
           values=('Original portraits','Automatic portraits'))
        self.portraits_btn.current(0)
        self.portraits_btn.pack(side='left',fill='x',expand=True)
        self.portraits_btn.bind('<<ComboboxSelected>>',self.toggle_portraits)
        cap_options=ttk.Frame(mid)
        cap_options.grid(row=2,column=1,sticky='new',padx=(20,0),pady=(6,0))
        self.cap_btn=ttk.Checkbutton(cap_options,text='Install Recon Squad 99',variable=self.cap)
        self.cap_btn.pack(anchor='w')
        ttk.Label(cap_options,textvariable=self.capstatus,style='Soft.TLabel',
                  wraplength=329).pack(anchor='w',pady=(3,0))
        self.stale=ttk.Button(left,textvariable=self.unmatched,command=self.drop_stale)
        foot=ttk.Frame(f)
        foot.grid(row=3,column=0,sticky='ew',pady=(10,0))
        foot.columnconfigure(0,weight=1)
        ttk.Label(foot,textvariable=self.message,style='Soft.TLabel',wraplength=475).grid(row=0,column=0,sticky='w')
        self.back=ttk.Button(foot,text='Restore backup…',command=self.restore)
        self.back.grid(row=0,column=1,padx=(8,6))
        self.commit=ttk.Button(foot,text='Apply mod',style='Apply.TButton',command=self.apply)
        self.commit.grid(row=0,column=2)
        self.refresh()
        if games and saves:win.after_idle(self.load)

    def report(self,err):
        if isinstance(err,ImportError) and (err.name or '').split('.')[0] in ('PIL','numpy'):
            err=PORTRAIT_RUNTIME
        messagebox.showerror(TITLE,str(err),parent=self.win)

    def progress(self,text):
        self.message.set(text)
        self.win.update_idletasks()

    def browse(self,var):
        folder=filedialog.askdirectory(parent=self.win,initialdir=var.get() or None)
        if folder:var.set(str(Path(folder)))

    def discard(self):
        p=self.project
        return (not p or not (p.dirty or self.cap.get()) or
                messagebox.askyesno(TITLE,'Discard unapplied changes?',parent=self.win))

    def show_loader_status(self):
        missing=studio.missing_loader_parts(self.project.game)
        if missing:
            self.look_hint.configure(text='Mod Loader setup needed. Studio cannot find '+
                ' and '.join(missing)+' beside AOT3.exe.',foreground='#ffd18b')
        else:
            self.look_hint.configure(text='Each scout keeps a copy when you reuse the slot.',foreground=SOFT)

    def exit(self):
        if self.discard():self.win.destroy()

    def show_cap_status(self):
        p=self.project
        self.cap.set(False)
        installed=cap99.installed_bonus(p.game,p.cap)
        enabled=False
        action='Install Recon Squad 99'
        if p.loader_cap:
            text='A file mod already controls the recruitment cap.'
        elif p.cap is not None and installed is None:
            text='Another recruitment archive is present. It will be left alone.'
        else:
            try:
                target=cap99.source_bonus(p.game)
            except (OSError,ValueError):
                text='Unsupported recruitment table in data0.arc. Cap changes are disabled.'
            else:
                enabled=installed!=target
                if installed is None:
                    text=(f'Raises the cap to 99 and preserves Skill Capacity +{target}.' if target else
                          'Raises the roster cap from 50 to 99. Party size stays the same.')
                elif enabled:
                    action='Refresh Recon Squad 99'
                    text=(f'Refresh to enable Skill Capacity +{target} with the 99 cap.' if target else
                          f'Refresh to remove the +{installed} bonus and keep the 99 cap.')
                else:
                    text=(f'Recon Squad 99 and Skill Capacity +{target} are installed.' if target else
                          'Recon Squad 99 is installed.')
        self.cap_btn.configure(text=action)
        self.cap_btn.state(['!disabled'] if enabled else ['disabled'])
        self.capstatus.set(text)

    def load(self):
        if not self.discard():return
        try:
            if not self.game.get() or not self.save.get():raise ValueError('Choose both folders first.')
            p=studio.Project(self.game.get(), self.save.get())
            self.project=p
            self.game.set(str(p.game))
            self.save.set(str(p.save))
            self.load_slots(p)
            self.search.set('')
            self.filter.set(False)
            self.show_cap_status()
            self.show_loader_status()
            if (p.looks or p.names) and studio.plugin_status(p.game)=='outdated':
                self.message.set('Choose Apply mod to update ScoutLooks. Your existing assignments will be kept.')
            else:
                self.message.set('Choose a scout to rename it or select several to assign one look.' if p.slots else
                                 'You can rename scouts now. Save a look in a numbered slot to change their appearance.')
            self.refresh()
        except Exception as e:self.report(e)

    def load_slots(self,p):
        self.slot.configure(values=[f'Slot {n}   /   {studio.slot_summary(data)}' for n,data in p.slots.items()])
        self.slot.set('')
        if p.slots:self.slot.current(0)

    def populate(self):
        p=self.project
        if not p:return
        old=self.table.selection()
        pos=self.table.yview()[0]
        self.table.delete(*self.table.get_children())
        term=self.search.get().strip().casefold()
        for r in p.people:
            saved=p.assigned(r)
            name=p.display_name(r)
            custom=saved or p.alias(r)
            if self.filter.get() and not custom:continue
            if term not in r['label'].casefold() and term not in name.casefold():continue
            label=f'Slot {saved[1]} copy  ·  Hair {saved[2][0x8f9]}' if saved else 'Original'
            if saved and p.other_side(r):
                label=f'Slot {saved[1]} copy  ·  Other side'
            if saved and p.show_cape(r):
                label+='  ·  Cape'
            tags=['accent'] if custom else []
            if r['slot']%2:tags.append('alt')
            self.table.insert('', 'end', iid=str(r['serial']), values=(r['serial'],name,label),tags=tags)
        self.table.selection_set([s for s in old if self.table.exists(s)])
        self.table.yview_moveto(pos)
        self.focus()

    def focus(self,*_):
        ids=self.table.selection()
        p=self.project
        self.rename_btn.state(['!disabled'] if p and len(ids)==1 else ['disabled'])
        can_preview=p and len(ids)==1 and p.assigned(p.by_id[int(ids[0])])
        self.preview_btn.state(['!disabled'] if can_preview else ['disabled'])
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
            self.selected.set(p.display_name(r))
            saved=p.assigned(r)
            original=f"Original name  ·  {r['name']}\n" if p.alias(r) else ''
            self.current.set(original+(studio.slot_summary(saved[2]) if saved else 'Original appearance'))

    def refresh(self):
        p=self.project
        self.undo_btn.state(['!disabled'] if p and p.undo else ['disabled'])
        self.portraits_btn.state(['disabled'])
        for btn in (self.back,self.commit):btn.state(['!disabled'] if p else ['disabled'])
        self.focus()
        if not p:return
        n=len(p.unmatched())
        looks=sum(bool(p.assigned(r)) for r in p.people)
        names=sum(bool(p.alias(r)) for r in p.people)
        self.portraits_btn.current(1 if p.auto_portraits else 0)
        if p.auto_portraits or looks:self.portraits_btn.state(['!disabled'])
        self.stats.set(f'{len(p.people)} scouts    /    {names} renamed    /    {looks} custom looks    /    {len(p.slots)} presets')
        if n:
            self.unmatched.set(f'Review {n} unmatched entries…')
            self.stale.pack(before=self.table,side='bottom',fill='x',pady=(6,0))
        else:self.stale.pack_forget()
        self.populate()

    def change(self,action):
        if not self.project:return
        try:
            action()
            self.refresh()
            self.message.set('Changes staged. Choose Apply mod when ready.'
                             if self.project.dirty or self.cap.get() else 'Matches installed settings.')
        except Exception as e:self.report(e)

    def toggle_portraits(self,*_):
        p=self.project
        if p is None:return
        p.auto_portraits=self.portraits_btn.current()==1
        if p.auto_portraits:
            self.message.set('Choose Apply mod to render portraits for scouts with a copied look.')
        else:
            self.message.set('Choose Apply mod to use the original portraits.')

    def preview(self):
        ids=self.table.selection()
        p=self.project
        if not p or len(ids)!=1:return
        scout=p.by_id[int(ids[0])]
        if not p.assigned(scout):return
        name=p.display_name(scout)
        previous=self.message.get()
        try:
            self.win.configure(cursor='watch')
            self.progress(f'Generating a preview for {name}…')
            rgba=p.preview(scout)
            self.win.configure(cursor='')
            self.progress(previous)
            chosen=portrait_dialog(self.win,p,scout,rgba)
            if chosen is not None and chosen!=(p.other_side(scout),p.show_cape(scout)):
                self.change(lambda:p.set_portrait(scout['serial'],*chosen))
                if not p.auto_portraits:
                    self.message.set('Choose Automatic portraits and Apply mod to use these settings in game.')
        except Exception as e:
            self.win.configure(cursor='')
            self.message.set(previous)
            self.report(e)

    def rename(self,*_):
        ids=self.table.selection()
        p=self.project
        if not p or len(ids)!=1:return
        r=p.by_id[int(ids[0])]
        parts=rename_dialog(self.win,r,p.alias(r))
        if parts is None:return
        if parts:self.change(lambda:p.rename(r['serial'],*parts))
        else:self.change(lambda:p.reset_name(r['serial']))

    def assign(self):
        def do():
            if self.slot.current()<0:raise ValueError('Choose a saved look.')
            slot=list(self.project.slots)[self.slot.current()]
            self.project.assign([int(s) for s in self.table.selection()],slot)
        self.change(do)

    def remove(self):
        self.change(lambda:self.project.remove([int(s) for s in self.table.selection()]))

    def undo(self):
        if self.project:self.change(self.project.undo_last)

    def drop_stale(self):
        serials=', '.join(map(str,sorted({k[0] for k in self.project.unmatched()})))
        if messagebox.askyesno(TITLE,'These scout IDs do not match this save.\n\n'+serials+
                 '\n\nRemove unmatched names and looks from the pending mod? If this is the wrong save, choose No and load the correct one.',parent=self.win):
            self.change(self.project.remove_unmatched)

    def restore(self):
        root=self.project.game/studio.CONFIG.parent/'backups'
        path=filedialog.askopenfilename(parent=self.win,title='Restore names, appearances or portrait settings',initialdir=str(root),
                                       filetypes=[('Studio backups',('names.bin.bak','scouts.bin.bak','mirrors.bin.bak','capes.bin.bak')),
                                                  ('Names','names.bin.bak'),('Appearances','scouts.bin.bak'),
                                                  ('Portrait settings',('mirrors.bin.bak','capes.bin.bak')),
                                                  ('Studio files',('names.bin','scouts.bin','mirrors.bin','capes.bin'))])
        if path:self.change(lambda:self.project.restore(path))

    def apply(self):
        p=self.project
        if not p:return
        try:
            if Path(self.game.get()).resolve()!=p.game or Path(self.save.get()).resolve()!=p.save:
                raise ValueError('The selected folders changed. Load the roster before applying.')
            if locations.is_running():raise ValueError('Close AOT3 before applying. Your changes are still staged.')
            self.show_loader_status()
            self.win.configure(cursor='watch')
            self.progress('Preparing mod files…')
            changes=p.plan(self.cap.get(),progress=self.progress)
            self.win.configure(cursor='')
            fallback=''
            if p.skipped:
                details=[]
                for serial,reason in sorted(p.skipped.items()):
                    who=f'#{serial}'
                    if serial in p.by_id:who+='  '+p.display_name(p.by_id[serial])
                    details.append(f'{who}  —  {reason}')
                fallback='\n\nScouts keeping their original portraits\n'+'\n'.join(details)
            if p.portrait_warnings:
                details = [f"#{serial}  {p.display_name(p.by_id[serial])}  —  {' '.join(notes)}"
                           for serial, notes in sorted(p.portrait_warnings.items())]
                fallback+='\n\nPortrait details to review\n'+'\n'.join(details)
            if not changes:
                self.message.set('No changes to apply.'+(' Some scouts keep their original portraits.' if p.skipped else ''))
                if fallback:review(self.win,'No changes to apply.'+fallback,confirm=False)
                return
            text=f'Apply to {p.game}\n\nCustom names  ·  {len(p.names)}\nCustom looks  ·  {len(p.looks)}\nSave files stay unchanged.'
            if p.unmatched():text+=f'\nUnmatched entries kept  ·  {len(p.unmatched())}'
            if studio.MIRRORS in changes or studio.CAPES in changes:
                text+=f'\nPortraits set to show the other side  ·  {len(p.mirrors)}'
                text+=f'\nPortraits with a cape  ·  {len(p.capes)}'
                if not p.auto_portraits:
                    text+='\nStudio will save the portrait settings. Enable Automatic portraits to see them in game.'
            if any(path in studio.PORTRAIT_PATHS or studio.portrait_layout.loose_path(path) for path in changes):
                if studio.ROUTES in changes and changes[studio.ROUTES][1] is None:
                    text+='\n\nStudio will remove its portrait file mod and restore the original portraits.'
                else:
                    text+=f'\n\nStudio will install {len(p.looks)-len(p.skipped)} automatically rendered portraits.'
                    if p.framework_portraits:
                        text+=' Outfit Framework will load the portraits from mods/Scout Portraits.'
                        if studio.portrait_pack.has_accessory_mount(p.game):
                            text+=(' After changing outfit packs, run Install in Accessory Loader '
                                   'before applying Studio. Sub-outfit variants may use the base outfit.')
                    elif studio.portrait_pack.layered(p.game):
                        text+=' The portrait index preserves installed resources. Apply again after changing accessories or outfits.'
                    if len(p.looks)>11:
                        text+=' Some slots may share art with another save or a future recruit. Reapply after roster changes.'
            if studio.CAP in changes:
                old,new=changes[studio.CAP]
                text+='\n\nRecon Squad 99 will set the recruitment cap to 99.'
                points=cap99.installed_bonus(p.game,new)
                if points:
                    text+=f' Skill capacity will include the +{points} bonus.'
                if old is not None and points < cap99.installed_bonus(p.game,old):
                    text+=' Skill capacity will decrease. Unequip any skills above the new limit before applying.'
                if old is not None:
                    text+=' Studio will back up the previous cap archive.'
            text+=fallback
            if studio.PLUGIN in changes and changes[studio.PLUGIN][0] is not None:
                text+='\n\nStudio will back up the previous plug-in before updating it.'
            if studio.PLUGIN in changes:
                text+=('\n\nSeparate face materials are experimental. Scouts with the same '
                       'base face as your player may still share the player’s skin texture.')
            text+='\n\nFiles to change\n'+'\n'.join(str(f) for f in changes)
            if not review(self.win,text,confirm=True):
                self.message.set('No files changed. Your edits are still staged.')
                return
            self.win.configure(cursor='watch')
            self.progress('Applying mod files…')
            backup=p.install(changes)
            self.show_cap_status()
            self.refresh()
            self.message.set('Mod applied. Start AOT3 to see the changes.'+(' Previous copies backed up.' if backup else '')+
                             (f' Original portraits kept  ·  {len(p.skipped)}' if p.skipped else ''))
        except Exception as e:
            self.win.configure(cursor='')
            self.message.set('Could not apply the mod. Check the reported issue before retrying.')
            self.report(e)
        finally:
            self.win.configure(cursor='')


if __name__=='__main__':
    win=tk.Tk()
    app=Editor(win)
    win.mainloop()
