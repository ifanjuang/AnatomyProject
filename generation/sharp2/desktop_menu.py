"""Standalone Windows preparation menu. No LichtFeld or ML import in the UI."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from viewer_bridge import prepare_command, resolve_result, launch_viewer
from worker_runtime import worker_env
from ui_state import Progress
import orbit_menu

ROOT=Path(__file__).resolve().parent
MULTIVIEW=ROOT.parents[1]/'tools'/'splats_multivues'/'gs_multivues.py'
CONFIG=Path(os.environ.get('LOCALAPPDATA', str(Path.home())))/'StableSplat'/'menu.json'

class Menu:
    def __init__(self, window):
        self.window=window; window.title('StableSplat — Prepare & View'); window.geometry('900x820'); window.minsize(740,710)
        self.proc=None; self.viewer=None; self.events=queue.Queue(); self.selection=None; self.cancelled=False; self.progress=Progress(); self.manager=None
        try: settings=json.loads(CONFIG.read_text(encoding='utf-8'))
        except (OSError,ValueError): settings={}
        if not isinstance(settings,dict):settings={}
        def var(value=''):return tk.StringVar(value=value)
        self.source=var();self.quality=var('enhanced');self.model=var('l');self.mp=var('4');self.focal=var('0');self.unit=var('px');self.sensor=var();self.scale=var('1');self.topology=var('off');self.output_root=var(settings.get('output_root',''));self.step=var('1')
        self.vr=var(os.environ.get('STABLESPLAT_VIEWER_VR',settings.get('vr',''))); self.desktop=var(os.environ.get('STABLESPLAT_VIEWER_DESKTOP',settings.get('desktop','')))
        self.ue=var(os.environ.get('STABLESPLAT_UE_VIEWER',os.environ.get('STABLESPLAT_VIEWER_UE',settings.get('ue','')))); self.backend=var(settings.get('backend','unreal') if settings.get('backend','unreal') in {'unity','unreal'} else 'unreal')
        self.ue_source=var(settings.get('ue_source',''));self.ue_source_parent=var(settings.get('ue_source_parent',''));self.ue_build_root=var(settings.get('ue_build_root',''))
        self.ue_async=tk.BooleanVar(value=False);self.ue.trace_add('write',lambda *_:self.ue_async.set(False))
        self.mode=var(settings.get('mode','desktop') if settings.get('mode','desktop') in {'vr','desktop'} else 'desktop');self.result=var();self.prefer=tk.BooleanVar(value=True);self.equirect=tk.BooleanVar(value=False);self.status=var('Select a photograph, video or existing Gaussian Splat.');self.auto=tk.BooleanVar(value=False)
        body=ttk.Frame(window,padding=14);body.pack(fill='both',expand=True);body.columnconfigure(0,weight=1);body.rowconfigure(3,weight=1)
        prep=ttk.LabelFrame(body,text='1   Prepare files',padding=10);prep.grid(row=0,column=0,sticky='ew',pady=(0,8));prep.columnconfigure(1,weight=1)
        self.pathrow(prep,0,'Source',self.source,lambda:self.pick(self.source,[('Images / videos','*.jpg *.jpeg *.png *.tif *.tiff *.bmp *.webp *.heic *.mp4 *.mov *.mkv *.avi *.webm *.m4v'),('All files','*')]))
        ttk.Button(prep,text='Image sequence…',command=lambda:self.pick_directory(self.source)).grid(row=1,column=2,sticky='e')
        self.pathrow(prep,2,'Output root (optional)',self.output_root,lambda:self.pick_directory(self.output_root))
        opts=ttk.Frame(prep);opts.grid(row=3,column=0,columnspan=3,sticky='ew',pady=4)
        for col,(label,value,choices,width) in enumerate([('Quality',self.quality,['enhanced','direct','original'],11),('DP2 model',self.model,['s','b','l','h'],6),('Max MP (0=native)',self.mp,None,9),('Refinement',self.topology,['off','gradient','lm'],10),('Frame step',self.step,None,6)]):
            ttk.Label(opts,text=label).grid(row=0,column=col,sticky='w',padx=4); self.field(opts,value,choices,width).grid(row=1,column=col,sticky='w',padx=4)
        cam=ttk.Frame(prep);cam.grid(row=4,column=0,columnspan=3,sticky='ew',pady=4)
        for col,(label,value,choices,width) in enumerate([('Focal (0=auto)',self.focal,None,11),('Unit',self.unit,['px','mm35','mm','hfov','vfov','dfov'],8),('Sensor width mm',self.sensor,None,12),('Metric scale',self.scale,None,10)]):
            ttk.Label(cam,text=label).grid(row=0,column=col,sticky='w',padx=4);self.field(cam,value,choices,width).grid(row=1,column=col,sticky='w',padx=4)
        actions=ttk.Frame(prep);actions.grid(row=5,column=0,columnspan=3,sticky='ew');self.prepare_button=ttk.Button(actions,text='Prepare',command=self.prepare);self.prepare_button.pack(side='left');self.cancel_button=ttk.Button(actions,text='Cancel',command=self.cancel,state='disabled');self.cancel_button.pack(side='left',padx=5);ttk.Checkbutton(actions,text='Open viewer after successful preparation',variable=self.auto).pack(side='left',padx=12)
        multi=ttk.Frame(prep);multi.grid(row=6,column=0,columnspan=3,sticky='ew',pady=(6,0));self.multi_button=ttk.Button(multi,text='Multi-view splat (video / photo folder)',command=self.multiview);self.multi_button.pack(side='left');ttk.Checkbutton(multi,text='360° (equirectangular) input',variable=self.equirect).pack(side='left',padx=8)
        orbit=ttk.Frame(prep);orbit.grid(row=7,column=0,columnspan=3,sticky='ew',pady=(6,0));self.last_orbit=None;self.finished=None;self.video=None;self.orbit_buttons={}
        for kind,title in orbit_menu.TITLES.items():
            self.orbit_buttons[kind]=ttk.Button(orbit,text=title+'…',command=lambda k=kind:orbit_menu.open_dialog(self,k,CONFIG.with_name('orbit.json')));self.orbit_buttons[kind].pack(side='left',padx=(0,6))
        view=ttk.LabelFrame(body,text='2   Visualize',padding=10);view.grid(row=1,column=0,sticky='ew',pady=(0,8));view.columnconfigure(1,weight=1)
        self.pathrow(view,0,'Result / asset',self.result,lambda:self.pick(self.result,[('Splats / asset','*.ply *.spz *.spx *.sog *.asset.json'),('All files','*')]))
        ttk.Button(view,text='Output folder…',command=self.pick_folder).grid(row=1,column=2,sticky='e');ttk.Checkbutton(view,text='Prefer verified accepted refinement',variable=self.prefer).grid(row=1,column=0,columnspan=2,sticky='w')
        self.pathrow(view,2,'Unity VR (legacy)',self.vr,lambda:self.pick(self.vr,[('Windows executable','*.exe')]))
        self.pathrow(view,3,'Unity Desktop (legacy)',self.desktop,lambda:self.pick(self.desktop,[('Windows executable','*.exe')]))
        self.pathrow(view,4,'UE5 packaged build',self.ue,lambda:self.pick(self.ue,[('Windows executable','*.exe')]))
        engines=ttk.Frame(view);engines.grid(row=5,column=0,columnspan=3,sticky='ew',pady=3)
        ttk.Label(engines,text='Renderer:').pack(side='left');ttk.Radiobutton(engines,text='Unity (legacy)',variable=self.backend,value='unity').pack(side='left',padx=8);ttk.Radiobutton(engines,text='Unreal Engine 5',variable=self.backend,value='unreal').pack(side='left');ttk.Button(engines,text='Viewer manager…',command=self.show_manager).pack(side='right')
        modes=ttk.Frame(view);modes.grid(row=6,column=0,columnspan=3,sticky='ew',pady=5)
        ttk.Radiobutton(modes,text='Desktop (no XR)',variable=self.mode,value='desktop').pack(side='left');ttk.Radiobutton(modes,text='VR (Unity fallback / UE lab)',variable=self.mode,value='vr').pack(side='left',padx=8)
        self.open_button=ttk.Button(modes,text='Open viewer',command=self.open);self.open_button.pack(side='right')
        ttk.Checkbutton(view,text='UE: Async PLY (patched build only)',variable=self.ue_async).grid(row=7,column=0,columnspan=3,sticky='w')
        ttk.Label(body,textvariable=self.status,wraplength=730).grid(row=2,column=0,sticky='ew',pady=(0,4))
        logframe=ttk.Frame(body);logframe.grid(row=3,column=0,sticky='nsew');logframe.columnconfigure(0,weight=1);logframe.rowconfigure(0,weight=1)
        self.log=tk.Text(logframe,height=8,wrap='none',state='disabled');self.log.grid(row=0,column=0,sticky='nsew');scroll=ttk.Scrollbar(logframe,command=self.log.yview);scroll.grid(row=0,column=1,sticky='ns');self.log.configure(yscrollcommand=scroll.set)
        ttk.Button(logframe,text='Copy log',command=self.copy_log).grid(row=1,column=0,sticky='e',pady=4)
        window.protocol('WM_DELETE_WINDOW',self.close);window.after(100,self.poll)
    @staticmethod
    def field(parent,value,choices,width):
        return ttk.Combobox(parent,textvariable=value,values=choices,state='readonly',width=width) if choices else ttk.Entry(parent,textvariable=value,width=width)
    @staticmethod
    def pathrow(parent,row,label,value,command):
        ttk.Label(parent,text=label).grid(row=row,column=0,sticky='w',padx=(0,8),pady=3);ttk.Entry(parent,textvariable=value).grid(row=row,column=1,sticky='ew',pady=3);ttk.Button(parent,text='Browse…',command=command).grid(row=row,column=2,padx=(6,0),pady=3)
    def pick(self,value,types):
        selected=filedialog.askopenfilename(filetypes=types)
        if selected:value.set(selected)
    def pick_directory(self,value):
        path=filedialog.askdirectory()
        if path:value.set(path)
    def pick_folder(self):self.pick_directory(self.result)
    def show_manager(self):
        from viewer_manager_ui import ViewerManagerDialog
        if self.manager is None:self.manager=ViewerManagerDialog(self)
        else:self.manager.window.lift()
    def append(self,line):
        self.log.configure(state='normal');self.log.insert('end',line+'\n');self.log.see('end');self.log.configure(state='disabled')
    def copy_log(self):
        self.window.clipboard_clear();self.window.clipboard_append(self.log.get('1.0','end-1c'))
    def save(self):
        CONFIG.parent.mkdir(parents=True,exist_ok=True);tmp=CONFIG.with_suffix('.tmp');tmp.write_text(json.dumps({'vr':self.vr.get(),'desktop':self.desktop.get(),'ue':self.ue.get(),'ue_source':self.ue_source.get(),'ue_source_parent':self.ue_source_parent.get(),'ue_build_root':self.ue_build_root.get(),'backend':self.backend.get(),'mode':self.mode.get(),'output_root':self.output_root.get()},indent=2),encoding='utf-8');tmp.replace(CONFIG)
    def prepare(self):
        if self.proc is not None:return
        if self.viewer is not None and self.viewer.poll() is None:
            messagebox.showwarning('Viewer running','Close the viewer before preparing another asset to release GPU memory.');return
        try:
            args=prepare_command(ROOT,self.source.get(),quality=self.quality.get(),model=self.model.get(),max_mp=float(self.mp.get()),focal=float(self.focal.get()),focal_unit=self.unit.get(),sensor_width_mm=float(self.sensor.get()) if self.sensor.get().strip() else None,metric_scale=float(self.scale.get()),topology=self.topology.get(),output_root=self.output_root.get(),step=int(self.step.get()))
            self.proc=subprocess.Popen(args,cwd=ROOT,env=worker_env(ROOT),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except (OSError,ValueError) as e: self.status.set(str(e));return
        self.follow()
    def multiview(self):
        """3DGS of one fixed subject from all its views (Nerfstudio), not the per-image Sharp2 preparation."""
        if self.proc is not None:return
        if self.viewer is not None and self.viewer.poll() is None:
            messagebox.showwarning('Viewer running','Close the viewer before preparing another asset to release GPU memory.');return
        source=self.source.get().strip();out_root=self.output_root.get().strip()
        if not MULTIVIEW.is_file():self.status.set('Multi-view tool missing: '+str(MULTIVIEW));return
        if not source or not out_root:self.status.set('Multi-view splat needs a source (video or photo folder) and an output root.');return
        out=Path(out_root)/(Path(source).stem+'-multiview-'+time.strftime('%Y%m%d-%H%M%S'))
        args=[sys.executable,'-u',str(MULTIVIEW),source,str(out)]+(['--360'] if self.equirect.get() else [])
        try:self.proc=subprocess.Popen(args,cwd=ROOT,env=worker_env(ROOT),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except (OSError,ValueError) as e: self.status.set(str(e));return
        self.follow()
    def launch(self,args):
        """orbit / ArtiFixer tools: same log, progress and Cancel as a preparation."""
        if self.proc is not None:self.status.set('A task is already running.');return False
        if self.viewer is not None and self.viewer.poll() is None:self.status.set('Close the viewer first to release GPU memory.');return False
        try:self.proc=subprocess.Popen(args,cwd=ROOT,env=worker_env(ROOT),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except (OSError,ValueError) as e:self.status.set(str(e));return False
        self.follow();return True
    @staticmethod
    def play(path):
        if os.name=='nt':os.startfile(path)
        else:subprocess.Popen(['xdg-open',path])
    def follow(self):
        self.finished=None;self.video=None
        for b in self.orbit_buttons.values():b.configure(state='disabled')
        self.cancelled=False;self.progress=Progress();self.cancel_button.configure(state='normal');self.multi_button.configure(state='disabled');self.prepare_button.configure(state='disabled');self.open_button.configure(state='disabled');self.status.set('Preparing…'); self.append('Started preparation');self.result.set('');self.selection=None
        proc=self.proc
        def read():
            job=None
            try:
                for line in proc.stdout:
                    line=line.rstrip('\r\n');self.events.put(('log',line))
                    if line.startswith('SHARP2_RESULT='):job=line.split('=',1)[1]
                    key,_,value=line.partition('=')
                    if key=='ORBIT_VIDEO':self.video=value
                    elif key in ('ORBIT_DONE','ARTIFIXER_DONE'):
                        self.finished=value
                        if key=='ORBIT_DONE':self.last_orbit=value
                self.events.put(('done',(proc.wait(),job)))
            except Exception as e:
                self.events.put(('log','Log reader error: '+str(e)));self.events.put(('done',(proc.wait(),None)))
        threading.Thread(target=read,daemon=True).start()
    def poll(self):
        for _ in range(250):
            try:event,value=self.events.get_nowait()
            except queue.Empty:break
            if event=='log':
                self.append(value)
                if not self.cancelled and self.progress.update(value):self.status.set(self.progress.label)
            elif event=='done':
                self.proc=None;self.prepare_button.configure(state='normal');self.multi_button.configure(state='normal');self.open_button.configure(state='normal');self.cancel_button.configure(state='disabled')
                code,job=value
                for b in self.orbit_buttons.values():b.configure(state='normal')
                if code==0 and self.finished and not self.cancelled:
                    self.status.set('Done: '+self.finished)
                    if self.video:
                        try:self.play(self.video)
                        except OSError as e:self.append('Cannot open the video: '+str(e))
                elif self.cancelled:self.status.set('Cancelled; no viewer launched. Partial outputs may remain on disk.')
                elif code==0 and job:
                    try:
                        self.selection=resolve_result(job,self.prefer.get());self.result.set(job);self.status.set(self.selection.label+' — '+self.selection.path.name+' '+self.selection.warning)
                        if self.auto.get():self.open()
                    except (OSError,ValueError) as e:self.status.set('Preparation output unavailable: '+str(e))
                else:self.status.set('Preparation failed or incomplete; inspect logs.')
        self.window.after(100,self.poll)
    def cancel(self):
        proc=self.proc
        if proc is None:return
        self.cancelled=True;self.cancel_button.configure(state='disabled');self.status.set('Cancellation requested…')
        if proc.poll() is not None:return
        if os.name!='nt':
            # This menu targets Windows; do not pretend to kill a Linux process tree.
            self.append('Process-tree cancellation is Windows-only; waiting for worker exit.');return
        try:
            r=subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=10)
            if r.returncode and proc.poll() is None:self.append('Cancellation failed; waiting for worker exit.')
        except (OSError,subprocess.TimeoutExpired) as e:self.append('Cancellation error: '+str(e))
    def open(self):
        if self.proc is not None:return
        if self.viewer is not None and self.viewer.poll() is None:self.status.set('Viewer already running; close it first.');return
        try:
            if not self.result.get().strip():raise ValueError('Select an existing asset or prepare one first')
            self.selection=resolve_result(self.result.get(),self.prefer.get());mode=self.mode.get();backend=self.backend.get();exe=self.ue.get() if backend=='unreal' else (self.desktop.get() if mode=='desktop' else self.vr.get())
            if not exe.strip():raise ValueError('Select the executable for the chosen mode')
            async_ply=backend=='unreal' and self.ue_async.get()
            self.viewer=launch_viewer(self.selection,exe,mode,backend,**({'async_ply':True} if async_ply else {}));warning=self.selection.warning
            if backend=='unreal' and self.selection.sequence_count>1:
                warning='Sequence submitted; paced playback experimental.' if async_ply else 'Manual frame selection; enable Async PLY only with a patched build for timed playback.'
            self.status.set('Viewer process started — '+self.selection.label+' '+warning);self.append('Viewer launched: '+str(self.selection.path));self.save()
        except (OSError,ValueError,TypeError,KeyError) as e:self.status.set(str(e));self.append(str(e))
    def close(self):
        if self.manager is not None and self.manager.busy:
            messagebox.showwarning('Source operation running','Finish the source operation before closing.');return
        if self.proc is not None:
            messagebox.showwarning('Preparation running','Cancel or finish the reconstruction before closing this menu.');return
        try:self.save()
        except OSError as e:self.append(str(e))
        self.window.destroy()


def main():
    root=tk.Tk();Menu(root);root.mainloop()

if __name__=='__main__':main()
