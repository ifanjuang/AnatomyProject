"""Small Tk dialog for the existing preparation menu. No rendering dependencies."""
import queue
import threading
import tkinter as tk
from tkinter import ttk
from viewer_manager import discover_builds, source_status, retrieve_side_by_side
from viewer_sources import REVISION


class ViewerManagerDialog:
    def __init__(self, menu):
        self.menu = menu
        self.window = tk.Toplevel(menu.window)
        self.window.title('UE5 viewer manager')
        self.window.geometry('770x440')
        self.window.minsize(630, 400)
        self.window.transient(menu.window)
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        self.busy = False
        self.events = queue.Queue()
        self.status = tk.StringVar(value='Builds are detected by path, not native runtime qualification.')
        self.selected = tk.StringVar()
        pane = ttk.Frame(self.window, padding=12)
        pane.pack(fill='both', expand=True)
        pane.columnconfigure(1, weight=1)
        ttk.Label(pane, text='Unreal Engine 5 — active viewer').grid(row=0, column=0, columnspan=3, sticky='w')
        ttk.Label(pane, text='Audited viewer revision: '+REVISION[:12]).grid(row=1, column=0, columnspan=3, sticky='w')
        menu.pathrow(pane,2,'Source checkout',menu.ue_source,lambda:menu.pick_directory(menu.ue_source))
        self.inspect_button = ttk.Button(pane,text='Inspect source',command=self.inspect)
        self.inspect_button.grid(row=3,column=1,sticky='w')
        menu.pathrow(pane,4,'New checkout parent',menu.ue_source_parent,lambda:menu.pick_directory(menu.ue_source_parent))
        self.retrieve_button = ttk.Button(pane,text='Retrieve audited revision (new folder)',command=self.retrieve)
        self.retrieve_button.grid(row=5,column=1,sticky='w')
        menu.pathrow(pane,6,'Packaged build folder',menu.ue_build_root,lambda:menu.pick_directory(menu.ue_build_root))
        ttk.Button(pane,text='Detect game executables',command=self.detect).grid(row=7,column=1,sticky='w')
        self.choices = ttk.Combobox(pane,textvariable=self.selected,state='readonly')
        self.choices.grid(row=8,column=0,columnspan=3,sticky='ew',pady=4)
        ttk.Button(pane,text='Use selected build',command=self.use).grid(row=9,column=1,sticky='w')
        ttk.Label(pane,textvariable=self.status,wraplength=660).grid(row=10,column=0,columnspan=3,sticky='ew',pady=8)
        ttk.Label(pane,text='Source retrieval does not compile or replace a viewer. Async PLY is an explicit build-dependent option.',wraplength=660).grid(row=11,column=0,columnspan=3,sticky='ew')
        self.window.after(100,self.poll)

    def _start(self, fn, path, operation):
        if self.busy or not path.strip():
            return
        self.busy = True
        self.inspect_button.configure(state='disabled')
        self.retrieve_button.configure(state='disabled')
        self.status.set(operation+'…')
        def work():
            try:
                self.events.put((operation, fn(path), None))
            except Exception as exc:
                self.events.put((operation, None, str(exc)))
        threading.Thread(target=work,daemon=True).start()

    def inspect(self):
        self._start(source_status,self.menu.ue_source.get(),'Inspect source')

    def retrieve(self):
        self._start(retrieve_side_by_side,self.menu.ue_source_parent.get(),'Retrieve sources')

    def detect(self):
        try:
            if not self.menu.ue_build_root.get().strip():
                raise ValueError('Select a packaged build folder')
            values = tuple(map(str,discover_builds(self.menu.ue_build_root.get())))
            self.choices.configure(values=values)
            self.selected.set(values[0] if len(values)==1 else '')
            self.status.set(f'{len(values)} candidate(s); select an executable. Capabilities and GPU readiness are unverified.')
        except (OSError,ValueError) as exc:
            self.status.set(str(exc))
            self.choices.configure(values=())
            self.selected.set('')

    def use(self):
        if not self.selected.get() or self.selected.get() not in self.choices.cget('values'):
            self.status.set('Select a detected game executable first.')
            return
        self.menu.ue.set(self.selected.get())
        self.menu.backend.set('unreal')
        self.menu.ue_async.set(False)
        try:
            self.menu.save()
        except OSError as exc:
            self.status.set('Build selected for this session; settings could not be saved: '+str(exc))
            return
        self.status.set('Build selected. Verify the patched backend before enabling Async PLY.')

    def poll(self):
        try:
            operation, result, error = self.events.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            self.inspect_button.configure(state='normal')
            self.retrieve_button.configure(state='normal')
            if error is not None:
                self.status.set(error)
            elif operation == 'Retrieve sources':
                self.menu.ue_source.set(str(result))
                try:
                    self.menu.save()
                except OSError as exc:
                    self.status.set('Source retrieved; settings not saved: '+str(exc))
                else:
                    self.status.set('Audited source retrieved. Existing build unchanged; compile separately.')
            else:
                self.status.set(f'{result.state}: {result.revision or "unknown revision"}')
        self.window.after(100,self.poll)

    def close(self):
        if self.busy:
            self.status.set('Source operation active; close after it finishes.')
            return
        try:
            self.menu.save()
        except OSError as exc:
            self.menu.append('Viewer manager settings not saved: '+str(exc))
        self.window.destroy()
        self.menu.manager = None
