from pathlib import Path
import math, re, os, subprocess, threading, queue, sys, time, uuid, json, tempfile, shutil, traceback, weakref
import lichtfeld as lf
from .resume_index import find as find_resume
from .worker_runtime import worker_python, worker_env
from .camera import focal_metadata, to_pixels, from_pixels
from .ui_state import LENS_KEYS, lens_get, lens_set, marker, loupe_geometry, Progress
from .scene_snapshots import SnapshotStack

IMAGES={'.jpg','.jpeg','.png','.tif','.tiff','.bmp','.webp'}
VIDEOS={'.mp4','.mov','.mkv','.avi','.webm','.m4v'}
def media_files(folder):
    return sorted((p.resolve() for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGES|VIDEOS),key=lambda p:([ (0,int(x)) if x.isdigit() else (1,x.casefold()) for x in re.split(r'(\d+)',p.name)],p.name))

class Sharp2Panel(lf.ui.Panel):
    id='sharp2'; label='Sharp2'; space=lf.ui.PanelSpace.MAIN_PANEL_TAB
    height_mode=lf.ui.PanelHeightMode.CONTENT
    template=str(Path(__file__).with_name('panel.rml')); update_policy="interval"; update_interval_ms=150
    def __init__(self):
        self.cal_a=''; self.cal_b=''; self.cal_distance=''; self.cal_unit='m'; self.calibration_ref=''; self.cal_source=None; self.cal_status='No reference applied'; self.cal_pick=''; self.semantic='off'; self.sampling='adaptive'; self.hd_mode='off'; self.hd_steps='12'; self.hd_max_mp='1'; self.grade_profile='auto'; self.point_budget='2500000'; self.advanced=False; self.collapsed={'console','actions'}; self.lens_mode='corrected'; self.distortion='0,0,0,0,0'; self.depth_optics=None; self.refine='0'; self.max_mp='4'; self.metric_scale='1'; self.background='off'; self.near='0'; self.far='0'; self.quality='enhanced'; self.model='l'; self.start='0'; self.end=''; self.step='1'; self.formats='PLY'; self.node='Sharp2-'+uuid.uuid4().hex[:8]; self.auto_load_gs=True; self.gs_snapshots=SnapshotStack(self.node,warm_hidden_limit=1); self.job_stage='selected'; self.job_stage_label='selected'; self.previous=None; self.current=None; self.result_path=None; self.path=''; self.focal=''; self.sensor_width_mm=''; self.status='Select input'; self.unit='auto'; self.width=0; self.height=0; self.source_kind=''; self.source_info='No source selected'; self.meta_focal=0.; self.metadata={}; self.precision='auto'; self.temporal='buffered'; self.window='16'; self.overlap='4'; self.lines=[]; self.level='INFO'; self.messages=queue.Queue(); self.proc=None; self.handle=None; self.snapshot=None; self.previous_snapshot=None; self.job_snapshot=None; self.signature=None; self.cancelled=False; self.batch=False; self.pending=[]; self.batch_total=0; self.batch_done=0; self.preview_uri=""; self.preview_dir=Path(tempfile.mkdtemp(prefix="sharp2-preview-")); self.preview_token=0; self.preview_messages=queue.Queue(); self.neighbors=[]; self.preview_status=""; self.log_path=None; self.log_offset=0; self.log_partial=b""; self.import_path=None; self.depth_proc=None; self.depth_cache=None; self.depth_source=None; self.depth_focal=None; self.depth_node=self.node+"-DepthPreview"; self.depth_log=None; self.depth_mode=None; self.resume_path=None; self.resume_requested=False; self.resume_lookup=None; self.resume_lookup_time=0
        self.depth_visible=False; self.depth_note=''; self.preview_loading=False; self.preview_target=None; self.progress=Progress(); self.started_at=None; self.hover=False; self.loupe_values=(0,0,0,0); self.hover_text=''; self.zoom='4'; self.doc=None; self.result_history=[]; self.phase_detail=''; self.lens_token=0; self.lens_messages=queue.Queue(); self.lens_uri=''; self.lens_status=''; self.mount_epoch=0
    def on_mount(self,doc):
        self.mount_epoch+=1; self.doc=doc
        self.refresh_preview_ui()
    def on_bind_model(self,ctx):
        m=ctx.create_data_model('sharp2')
        for name in ('cal_a','cal_b','cal_distance','cal_unit','semantic','sampling','grade_profile','point_budget','hd_mode','hd_steps','hd_max_mp','path','focal','sensor_width_mm','level','quality','model','start','end','step','unit','precision','temporal','window','overlap','near','far','background','max_mp','metric_scale','refine','lens_mode','distortion'):
            m.bind(name,lambda n=name:getattr(self,n),lambda v,n=name:self.set_value(n,v))
        for fmt in ('PLY','RGB','NPZ','PNG16','EXR','MAPS'):
            m.bind('fmt_'+fmt.lower(),lambda f=fmt:f in self.formats.split(','),lambda v,f=fmt:self.set_format(f,v))
        m.bind('advanced',lambda:self.advanced,lambda v:self.set_advanced(v))
        m.bind('auto_load_gs',lambda:self.auto_load_gs,lambda v:self.set_auto_load_gs(v))
        m.bind_func('cal_available',lambda:self.source_kind=='image' and not self.batch and self.quality!='original')
        m.bind_func('cal_image',self.cal_image_uri)
        m.bind_func('has_cal_image',self.cal_image_available)
        m.bind_func('can_pick_cal',lambda:self.cal_ready() and not self.busy())
        m.bind_func('depth_note',lambda:self.depth_note)
        m.bind_func('can_reproject',self.can_reproject)
        m.bind_func('busy',self.busy)
        m.bind_func('can_preview',lambda:not self.busy() and self.source_kind=='image' and bool(self.width) and self.lens_valid())
        m.bind_func('hd_available',lambda:self.quality=='direct' and self.source_kind=='image' and not self.batch and 'PLY' in self.formats.split(','))
        m.bind_func('has_result',lambda:bool(self.import_path))
        m.bind_func('can_revert',lambda:not self.busy() and (self.gs_snapshots.can_revert() or len(self.result_history)>1))
        m.bind_func('active_gs',self.active_gs_label)
        m.bind_func('progress_label',self.progress_label)
        m.bind_func('progress_width',lambda:str(self.progress.percent)+'%')
        m.bind_func('progress_known',lambda:self.progress.total is not None or self.progress.complete)
        m.bind_func('phase_detail',lambda:self.phase_detail)
        m.bind_func('elapsed',self.elapsed)
        m.bind_func('lens_info',lambda:'Optical correction requires known focal length and a valid image mapping.' if self.lens_mode=='brown' else '')
        m.bind_func('lens_image',lambda:self.source_kind=='image' and not self.batch)
        m.bind_func('lens_valid',self.lens_valid)
        for key in LENS_KEYS:
            m.bind('lens_'+key,lambda k=key:lens_get(self.distortion,k),lambda v,k=key:self.set_lens(k,v))
            m.bind_func('value_'+key,lambda k=key:format(lens_get(self.distortion,k),'.3f'))
        m.bind_func('lens_uri',lambda:self.lens_uri)
        m.bind_func('has_lens_preview',lambda:bool(self.lens_uri))
        m.bind_func('lens_status',lambda:self.lens_status)
        m.bind_func('can_lens_preview',lambda:not self.busy() and self.lens_valid() and self.lens_mode=='brown')
        m.bind_event('lens_preview',lambda h,e,a:self.preview_lens())
        m.bind_event('reset_lens',lambda h,e,a:self.set_value('distortion','0,0,0,0,0'))
        m.bind_event('preview_focal',lambda h,e,a:self.use_preview_focal())
        m.bind_func('can_preview_focal',self.can_use_preview_focal)
        m.bind_func('cal_armed',lambda:bool(self.cal_pick))
        m.bind_func('can_calibrate',self.can_calibrate)
        for point in ('a','b'):
            m.bind_func('has_'+point,lambda p=point:marker(getattr(self,'cal_'+p),self.width,self.height) is not None)
            for axis,i in [('left',0),('top',1)]:
                m.bind_func(point+'_'+axis,lambda p=point,j=i:format((marker(getattr(self,'cal_'+p),self.width,self.height) or (0,0))[j],'.6f')+'%')
        m.bind('zoom',lambda:self.zoom,lambda v:self.set_zoom(v))
        m.bind_func('loupe_visible',lambda:self.hover and bool(self.cal_pick))
        m.bind_func('hover_text',lambda:self.hover_text)
        for key,i in [('loupe_w',0),('loupe_h',1),('loupe_x',2),('loupe_y',3)]:
            m.bind_func(key,lambda j=i:format(self.loupe_values[j],'.3f')+'px')
        m.bind_event('hover_cal',lambda h,e,a:self.hover_cal(e))
        m.bind_event('leave_cal',lambda h,e,a:self.leave_cal())
        m.bind_func('cal_status',lambda:self.cal_status)
        m.bind_func('cal_pick',lambda:self.cal_pick)
        for section in ('source','camera','calibration','reconstruction','sequence','output','actions','console'):
            m.bind_func('open_'+section,lambda n=section:n not in self.collapsed)
            m.bind_event('toggle_'+section,lambda h,e,a,n=section:self.toggle_section(n))
        m.bind_event('pick_cal',lambda h,e,a:self.pick_cal(e))
        m.bind_event('pick_a',lambda h,e,a:self.arm_pick('A'))
        m.bind_event('pick_b',lambda h,e,a:self.arm_pick('B'))
        m.bind_func('depth_formats_disabled',lambda:self.quality=='original' or self.proc is not None)
        m.bind_func('formats_disabled',lambda:self.proc is not None)
        # Diagnostic mode: never enter the native scene loader at job completion.
        m.bind_func('can_import',lambda:not self.busy() and self.import_path is not None)
        m.bind('batch',lambda:self.batch,lambda v:self.set_batch(v))
        m.bind_func('preview_uri',lambda:self.preview_uri)
        m.bind_func('preview_status',lambda:self.preview_status)
        m.bind_func('has_preview',lambda:bool(self.preview_uri))
        m.bind_func('preview_loading',lambda:self.preview_loading)
        m.bind_func('can_refresh_preview',lambda:bool(self.preview_target) and not self.busy() and not self.preview_loading)
        m.bind_event('refresh_preview',lambda h,e,a:self.retry_preview())
        m.bind_func('can_prev',lambda:self.nav_index()>0 and self.proc is None)
        m.bind_func('can_next',lambda:bool(self.neighbors) and self.nav_index()<len(self.neighbors)-1 and self.proc is None)
        m.bind_func('folder_info',lambda:f'{len(self.neighbors)} media files in folder')
        m.bind_func('source_info',lambda:self.source_info)
        m.bind_func('camera_info',self.camera_info)
        m.bind_func('physical_focal_mode',lambda:self.unit=='physical_mm')
        m.bind_func('geometry_contract',self.geometry_contract)
        m.bind_func('sharp_focal_ready',lambda:(self.pixel_focal_safe() or 0)>0)
        m.bind_func('metadata_status',self.metadata_status)
        m.bind_func('metadata_details',self.metadata_details)
        m.bind_func('metadata_available',lambda:bool(self.meta_focal))
        m.bind_func('focal_input_disabled',lambda:self.busy() or self.unit=='auto' or self.batch)
        m.bind_func('can_use_metadata',lambda:bool(self.meta_focal) and not self.busy() and not self.preview_loading)
        m.bind_event('use_metadata',lambda h,e,a:self.use_metadata())
        m.bind_func('can_run',self.can_run)
        m.bind_func('can_generate_sharp',lambda:self.can_run_stage('sharp'))
        m.bind_func('can_generate_depth_gs',lambda:self.can_run_stage('depth_gs'))
        m.bind_func('can_generate_selected',lambda:self.can_run_stage('enhanced'))
        m.bind_func('can_resume',self.can_resume)
        m.bind_func('is_sequence',lambda:self.source_kind in ('video','sequence'))
        m.bind_func('status',lambda:self.status)
        m.bind_func('logs',self.filtered)
        m.bind_func('copy_log_status',lambda:getattr(self,'copy_log_status',''))
        m.bind_func('can_copy_log',lambda:bool(self.lines) or bool(self.log_path and Path(self.log_path).is_file()) or bool(self.depth_log and Path(self.depth_log).is_file()))
        for name,fn in [('prev_file',lambda:self.navigate(-1)),('next_file',lambda:self.navigate(1)),('image',self.image),('video',self.video),('generate_sharp',self.generate_sharp_base),('generate_depth_gs',self.generate_depth_gs),('generate_selected',self.generate_selected),('resume',self.resume),('cancel',self.cancel),('clear',self.clear),('copy_full_log',self.copy_full_log),('revert',self.revert),('import_result',self.import_result),('depth_preview',self.generate_depth_preview),('reproject_depth',self.reproject_depth),('hide_depth',self.hide_depth),('calibrate',self.calibrate_preview),('reset_calibration',self.reset_calibration)]:
            m.bind_event(name,lambda h,e,a,f=fn:f())
        self.handle=m.get_handle()
    def busy(self):return self.proc is not None or self.depth_proc is not None
    def set_auto_load_gs(self,v):
        self.auto_load_gs=v is True or str(v).lower() in ('true','1')
        self.dirty()
    def active_gs_label(self):
        active=self.gs_snapshots.active
        if active is None:return 'No GS snapshot loaded'
        residency='loaded' if active.loaded else 'on disk'
        return f'Active GS · {active.stage} · {active.path.name} · {residency}'
    def lens_valid(self):
        try:return self.lens_mode!='brown' or (self.source_kind=='image' and not self.batch and self.pixel_focal()>0)
        except (ValueError,TypeError,ZeroDivisionError):return False
    def set_lens(self,key,value):
        if self.busy():return
        try:self.set_value('distortion',lens_set(self.distortion,key,value))
        except (ValueError,TypeError):return
    def invalidate_lens_preview(self):
        self.lens_token+=1;self.lens_uri='';self.lens_status=''
    def preview_lens(self):
        if self.busy() or not self.lens_valid() or self.lens_mode!='brown':return
        self.invalidate_lens_preview();token=self.lens_token;self.lens_status='Checking optical mapping…';self.dirty()
        root=Path(__file__).parent;target=self.preview_dir/f'lens-{token}.png'
        epoch=self.mount_epoch
        args=[str(worker_python(root)),str(root/'lens_preview.py'),self.path,str(target),'--focal',str(self.pixel_focal()),'--distortion='+self.distortion]
        def work():
            try:
                r=subprocess.run(args,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=60,cwd=str(root),env=worker_env(root),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                if r.returncode:raise RuntimeError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'Lens preview failed')
                self.lens_messages.put((token,target,None))
            except Exception as e:self.lens_messages.put((token,target,str(e)))
            finally:self.wake_ui(epoch)
        threading.Thread(target=work,daemon=True).start()
    def cal_ready(self):
        return bool(self.cal_image_available() and self.focal_matches_depth())
    def focal_matches_depth(self):
        f=self.pixel_focal_safe()
        return f is not None and self.depth_focal is not None and math.isclose(f,self.depth_focal,rel_tol=1e-8,abs_tol=1e-6)
    def cal_image_available(self):
        # With already corrected RGB, a focal edit does not move image pixels.
        return bool(self.depth_cache and self.depth_optics==(self.lens_mode,self.distortion) and (self.lens_mode=='corrected' or self.focal_matches_depth()))
    def can_reproject(self):
        return bool(not self.busy() and self.width and self.depth_cache and self.depth_optics==(self.lens_mode,self.distortion) and self.pixel_focal_safe() is not None and (self.lens_mode=='corrected' or self.focal_matches_depth()))
    def camera_edited(self, optical=False):
        self.invalidate_lens_preview()
        self.invalidate_calibration(clear_points=optical or self.lens_mode=='brown')
        self.metric_scale='1'
        if optical:self.depth_cache=None
        if self.depth_visible:
            self.depth_note=('Previous 3D preview retained · redo Depth S (optical mapping changed).' if optical or self.lens_mode=='brown' else 'Previous 3D preview retained · update cached projection or redo Depth S.')
        if self.depth_cache and not self.cal_ready():
            self.cal_status='Redo Depth S before applying metric calibration.'
    def can_calibrate(self):
        if self.busy() or not self.cal_ready():return False
        try:
            from .calibration_ui import make_reference
            make_reference(self.cal_a,self.cal_b,self.cal_distance,self.cal_unit,self.width,self.height)
            return True
        except (ValueError,TypeError,KeyError,ZeroDivisionError):return False
    def pixel_focal_safe(self):
        try:return self.pixel_focal()
        except (ValueError,TypeError,ZeroDivisionError):return None
    def cal_image_uri(self):
        if not self.cal_image_available():return ''
        path=self.depth_cache/'000000.native.png'
        return (path if path.is_file() else self.depth_cache/'000000.png').as_uri()
    def cached_native_focal(self):
        if not self.depth_cache:return None
        try:
            frame=json.loads((self.depth_cache/'depth_manifest.json').read_text())['frames'][0]
            f=float(frame.get('native_focal_px') or 0)
            if not f:
                f=float(frame['focal_px'])*self.width/int(frame['width'])
            return f if math.isfinite(f) and f>0 else None
        except (OSError,ValueError,KeyError,TypeError,ZeroDivisionError):return None
    def can_use_preview_focal(self):
        f=self.cached_native_focal()
        current=self.pixel_focal_safe() or 0
        return bool(not self.busy() and self.lens_mode=='corrected' and f and not math.isclose(current,f,rel_tol=1e-8,abs_tol=1e-6))
    def use_preview_focal(self):
        if self.busy() or self.lens_mode!='corrected':return
        try:
            f=self.cached_native_focal()
            if not f:raise ValueError('Invalid preview focal')
            old=self.pixel_focal_safe(); self.unit='px'; self.focal=format(f,'.9g')
            if old is None or not math.isclose(old,f,rel_tol=1e-8,abs_tol=1e-6):self.camera_edited()
            self.depth_focal=f
            self.status='DP2 focal locked for all methods · depth compatible'; self.dirty()
        except (OSError,ValueError,KeyError,TypeError) as e:self.status=str(e);self.dirty()
    def set_zoom(self,v):
        if str(v) in ('2','4','8'):self.zoom=str(v);self.dirty()
    def dirty_hover(self):
        if self.handle and hasattr(self.handle,'dirty'):
            for n in ('loupe_visible','hover_text','loupe_w','loupe_h','loupe_x','loupe_y'):self.handle.dirty(n)
        elif self.handle:self.dirty()
    def leave_cal(self):
        if self.hover:self.hover=False;self.dirty_hover()
    def hover_cal(self,event):
        if not self.cal_pick or self.busy() or not self.cal_ready():self.leave_cal();return
        try:
            from .calibration_ui import display_pixel
            t=event.current_target()
            x,y=display_pixel(float(event.get_parameter('mouse_x')),float(event.get_parameter('mouse_y')),t.absolute_left,t.absolute_top,t.absolute_width,t.absolute_height,self.width,self.height)
            loupe=self.doc.get_element_by_id('cal-loupe') if self.doc else None
            if loupe is None:return
            self.loupe_values=loupe_geometry(x/(self.width-1),y/(self.height-1),t.absolute_width,t.absolute_height,loupe.absolute_width,loupe.absolute_height,float(self.zoom))
            self.hover_text=f'X {x:.1f} · Y {y:.1f} px';self.hover=True;self.dirty_hover()
        except (ValueError,TypeError,AttributeError,ZeroDivisionError):self.leave_cal()
    def progress_label(self):
        if self.depth_proc:return 'Depth preview · '+str(self.depth_mode)
        if self.proc:
            hd=self.hd_mode!='off' and self.quality=='direct' and self.source_kind=='image' and not self.batch and 'PLY' in self.formats.split(',')
            phases=(['sharp'] if self.resume_requested else ['depth','sharp'])+(['refine'] if hd else [])
            stages='Reconstruction' if self.quality=='original' else (f'{phases.index(self.progress.phase)+1}/{len(phases)}' if self.progress.phase in phases else 'Preparing')
            return f'File {self.batch_done+1}/{self.batch_total} · {stages} · {self.progress.label}'
        return self.status
    def elapsed(self):
        return f'{int(time.monotonic()-self.started_at)} s elapsed' if self.busy() and self.started_at is not None else ''
    def set_advanced(self,v):
        self.advanced=v is True or str(v).lower() in ('true','1'); self.dirty()
    def toggle_section(self,n):
        if n in self.collapsed:self.collapsed.remove(n)
        else:self.collapsed.add(n)
        self.dirty()
    def invalidate_calibration(self,clear_points=False):
        if self.calibration_ref:self.metric_scale='1'
        self.calibration_ref=''; self.cal_source=None; self.cal_status='No reference applied'; self.cal_pick=''; self.hover=False
        if clear_points:self.cal_a=self.cal_b=''
    def arm_pick(self,which):
        if self.busy() or not self.cal_ready():return
        self.cal_pick=which; self.cal_status='Click point '+which+' on the rectified preview'; self.dirty()
    def pick_cal(self,event):
        if not self.cal_pick or self.busy() or not self.cal_ready():return
        try:
            target=event.current_target()
            from .calibration_ui import display_pixel
            x,y=display_pixel(float(event.get_parameter('mouse_x')),float(event.get_parameter('mouse_y')),target.absolute_left,target.absolute_top,target.absolute_width,target.absolute_height,self.width,self.height)
            self.set_value('cal_a' if self.cal_pick=='A' else 'cal_b',f'{x:.2f},{y:.2f}')
            self.cal_pick=''; self.hover=False; self.cal_status='Point selected; apply reference distance'; self.dirty()
        except Exception as e:self.cal_status='Click unavailable; enter coordinates manually: '+str(e); self.dirty()
    def set_batch(self,v):
        if self.proc or self.depth_proc:return
        self.batch=v is True or str(v).lower() in ('true','1');
        if self.batch:
            if self.sampling=='surface-native': self.sampling='surface'
            self.invalidate_lens_preview(); self.invalidate_calibration(clear_points=True); self.metric_scale='1'
            if self.lens_mode=='brown':
                self.lens_mode='corrected'; self.depth_cache=None; self.hide_depth(); self.lines.append('[INFO] Lens correction disabled for mixed batch')
        self.dirty()
    def set_format(self,fmt,value):
        if self.proc is not None or (self.quality=='original' and fmt not in ('PLY','RGB')):return
        selected=set(self.formats.split(','))
        if value is True or str(value).lower() in ('true','1'):selected.add(fmt)
        else:selected.discard(fmt)
        self.formats=','.join(f for f in ('PLY','RGB','NPZ','PNG16','EXR','MAPS') if f in selected)
        self.dirty()
    def nav_index(self):
        try:
            key=os.path.normcase(str(Path(self.path.strip().strip('"')).resolve()))
            return next((i for i,p in enumerate(self.neighbors) if os.path.normcase(str(p.resolve()))==key),-1)
        except (ValueError,OSError):return -1
    def navigate(self,delta):
        if self.proc is not None or self.depth_proc is not None:return
        i=self.nav_index()+delta
        if 0<=i<len(self.neighbors):
            self.path=str(self.neighbors[i]); self.inspect()
    def request_redraw(self):
        # UI thread only. Older hosts can still use the interval update policy.
        redraw=getattr(lf.ui,'request_redraw',None)
        if callable(redraw):redraw()
    def wake_ui(self,epoch):
        # A worker may ask the host to schedule a callback; never touch RML or
        # the native scene from a worker thread. Reject callbacks after unmount.
        schedule=getattr(lf.ui,'schedule_on_ui_thread',None)
        if not callable(schedule):return
        ref=weakref.ref(self)
        def deliver():
            panel=ref()
            if panel is None or panel.doc is None or panel.mount_epoch!=epoch:return
            panel.on_update(panel.doc)
            panel.refresh_preview_ui()
        try:schedule(deliver)
        except Exception as e:self.host_trace('UI wake scheduling failed: '+str(e))
    def watch_depth_worker(self,proc):
        epoch=self.mount_epoch
        def wait():
            try:proc.wait()
            except Exception as e:self.host_trace('Depth wait failed: '+str(e))
            finally:self.wake_ui(epoch)
        threading.Thread(target=wait,daemon=True).start()
    def scene_changed(self,scene):
        # invalidate_cache alone is documented as not triggering viewport redraw.
        notify=getattr(scene,'notify_changed',None)
        if callable(notify):notify()
        else:scene.invalidate_cache()
        self.request_redraw()
    def refresh_preview_ui(self):
        # Only on the LichtFeld UI thread; worker threads publish to the queue.
        self.dirty()
        if self.handle and hasattr(self.handle,'request_update'):
            self.handle.request_update()
        self.request_redraw()
    def retry_preview(self):
        if self.busy() or self.preview_loading or self.preview_target is None:return
        self.request_preview(self.preview_target)
    def request_preview(self,p):
        self.preview_token+=1; token=self.preview_token; self.preview_target=Path(p); self.preview_uri=''; self.preview_status='Loading preview...'; self.preview_loading=True
        self.refresh_preview_ui()
        root=Path(__file__).parent; target=self.preview_dir/f'{token}.png'; py=worker_python(root); epoch=self.mount_epoch
        def work():
            try:
                r=subprocess.run([str(py),str(root/'preview_media.py'),str(p),str(target)],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30,cwd=str(root),env=worker_env(root),creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                if r.returncode:raise RuntimeError(r.stderr[-1000:])
                if not target.is_file() or target.stat().st_size==0:raise RuntimeError('Preview PNG missing or empty')
                self.preview_messages.put((token,target,json.loads(r.stdout),None))
            except Exception as e:self.preview_messages.put((token,target,None,str(e)))
            finally:self.wake_ui(epoch)
        threading.Thread(target=work,daemon=True).start()
    def set_value(self,n,v):
        if (self.proc is not None or self.depth_proc is not None) and n!='level':return
        v=str(v)
        if getattr(self,n)==v:return
        old_focal=self.pixel_focal_safe() if n in ('focal','unit','sensor_width_mm') else None
        if n=='unit':
            try:
                old=self.pixel_focal() or self.meta_focal
                if old and v=='physical_mm' and self.width and float(self.sensor_width_mm)>0: self.focal=str(round(old*float(self.sensor_width_mm)/self.width,6))
                elif old and v!='auto' and (v=='px' or self.width): self.focal=str(round(from_pixels(old,v,self.width,self.height),6))
                elif v=='auto': self.focal=self.metadata_focal_text()
                else: self.focal=''
            except (ValueError,ZeroDivisionError): self.focal=''
        setattr(self,n,v)
        if n in ('cal_a','cal_b','cal_distance','cal_unit'):self.invalidate_calibration()
        if n=='metric_scale':self.calibration_ref=''; self.cal_source=None; self.cal_status='Manual metric scale'
        if n=='quality' and v=='original':
            self.invalidate_calibration()
            self.background='off'
            self.formats=','.join(f for f in self.formats.split(',') if f in ('PLY','RGB')) or 'PLY'
        if n in ('focal','unit','sensor_width_mm'):
            new_focal=self.pixel_focal_safe()
            if old_focal is None or new_focal is None or not math.isclose(old_focal,new_focal,rel_tol=1e-8,abs_tol=1e-6):self.camera_edited()
        if n in ('lens_mode','distortion'):self.camera_edited(optical=True)
        if n in ('near','far','metric_scale') and self.depth_visible:
            self.depth_note='Previous 3D preview retained · update cached projection or redo Depth S.'
        if n=='path':
            self.inspect()
        self.dirty()
    def display(self,path,node=None):
        node=node or self.node
        splat=lf.io.load(str(path)).splat_data
        if splat is None:raise RuntimeError('No splat data')
        scene=lf.get_scene()
        if scene is None:raise RuntimeError('No active scene')
        temp=node+'__next'
        scene.add_splat(name=temp,means=splat.means_raw,sh0=splat.sh0_raw,shN=splat.shN_raw,scaling=splat.scaling_raw,rotation=splat.rotation_raw,opacity=splat.opacity_raw,sh_degree=splat.active_sh_degree,scene_scale=splat.scene_scale)
        old=scene.get_node(node)
        if old:scene.remove_node(old.name)
        scene.rename_node(temp,node); self.scene_changed(scene)
    def _load_splat_payload(self,path):
        loaded=lf.io.load(str(path))
        splat=loaded.splat_data
        if splat is None:raise RuntimeError('No Gaussian splat data in '+str(path))
        return splat
    def load_gs_snapshot(self,path,stage=None):
        path=Path(path).resolve()
        active=self.gs_snapshots.active
        if active is not None and active.path==path and active.loaded:
            self.status='GS already loaded · '+active.stage
            return active
        scene=lf.get_scene()
        if scene is None:raise RuntimeError('No active LichtFeld scene')
        record=self.gs_snapshots.commit(scene,path,stage or self.job_stage_label,self._load_splat_payload)
        self.scene_changed(scene)
        self.host_trace(f'GS snapshot loaded after worker exit: {record.node_name} <- {record.path}')
        self.status=f'Loaded GS · {record.stage} · previous snapshot hidden'
        return record
    def hide_depth(self):
        self.depth_visible=False; self.depth_note=''
        try:
            scene=lf.get_scene()
            if scene and scene.get_node(self.depth_node):scene.remove_node(self.depth_node); self.scene_changed(scene)
        except Exception as e:self.lines.append('[WARNING] '+str(e))
        if self.doc is not None:self.dirty()
    def launch_depth_worker(self,args,mode):
        root=Path(__file__).parent; py=worker_python(root)
        env=worker_env(root)
        self.depth_log=self.preview_dir/'depth-worker.log'
        with self.depth_log.open('wb') as out:
            self.depth_proc=subprocess.Popen([str(py),'-u']+args,stdout=out,stderr=subprocess.STDOUT,cwd=str(root),env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.depth_mode=mode; self.progress=Progress(); self.phase_detail=''; self.started_at=time.monotonic(); self.status='Depth preview: '+mode; self.refresh_preview_ui(); self.watch_depth_worker(self.depth_proc)
    def generate_depth_preview(self):
        if self.proc or self.depth_proc or self.source_kind!='image' or not self.width or not self.lens_valid():return
        try:
            root=Path(__file__).parent; job=self.preview_dir/uuid.uuid4().hex; job.mkdir()
            self.depth_cache=None; self.depth_pending=job/'cache'; self.depth_source=self.source_signature(); self.depth_focal=self.pixel_focal(); self.depth_optics=(self.lens_mode,self.distortion)
            self.launch_depth_worker([str(root/'engine.py'),self.path,'--phase','depth','--job-dir',str(job),'--model','s','--max-mp','1','--formats','NPZ','--lens-mode',self.lens_mode,'--distortion='+self.distortion]+self.camera_cli_args(),'inference')
        except Exception as e:self.status=str(e); self.dirty()
    def reproject_depth(self):
        if self.proc or self.depth_proc or not self.depth_cache:return
        try:
            if self.depth_optics!=(self.lens_mode,self.distortion):raise ValueError('Lens profile changed: redo depth')
            if self.lens_mode=='brown' and not self.focal_matches_depth():raise ValueError('Rectified lens focal changed: redo depth')
            if self.source_signature()!=self.depth_source:raise ValueError('Source changed: regenerate preview')
            root=Path(__file__).parent
            with (self.depth_cache/'depth_manifest.json').open() as f:meta=json.load(f)
            # Cache focal is in resized image pixels; use the actual cached width.
            w=meta['frames'][0]['width']
            focal=self.pixel_focal()*w/self.width if self.pixel_focal() else 0
            self.depth_ply=self.preview_dir/'depth-preview.ply'
            self.launch_depth_worker([str(root/'depth_preview.py'),str(self.depth_cache),str(self.depth_ply),'--focal',str(focal),'--near',self.near,'--far',self.far,'--scale',self.metric_scale],'projection')
        except Exception as e:self.status=str(e); self.dirty()
    def reset_calibration(self):
        if self.proc or self.depth_proc:return
        self.invalidate_calibration(clear_points=True); self.metric_scale='1'; self.dirty(); self.reproject_depth()
    def calibrate_preview(self):
        if self.proc or self.depth_proc or not self.depth_cache or self.quality=='original' or self.batch:return
        try:
            import numpy as np
            from .calibration import evaluate_reference
            from .calibration_ui import make_reference
            if self.source_signature()!=self.depth_source or self.depth_optics!=(self.lens_mode,self.distortion):raise ValueError('Redo depth preview first')
            if not self.focal_matches_depth():raise ValueError('Redo depth after focal change')
            ref=make_reference(self.cal_a,self.cal_b,self.cal_distance,self.cal_unit,self.width,self.height)
            with np.load(self.depth_cache/'000000.npz') as data:
                record=evaluate_reference(data['depth'],float(data['focallength_px']),ref)
            self.cal_source=self.source_signature(); self.calibration_ref=json.dumps(ref,separators=(',',':')); self.metric_scale=str(record['metric_scale'])
            self.cal_status='Preview: %.3f m; scale %.5f. Recomputed on final DP2.'%(record['estimated_m'],record['metric_scale'])
            self.lines.append('[INFO] '+self.cal_status); self.dirty(); self.reproject_depth()
        except Exception as e:self.cal_status=str(e); self.dirty()
    def poll_depth_preview(self):
        if not self.depth_proc or self.depth_proc.poll() is None:return False
        code=self.depth_proc.returncode; self.depth_proc=None
        self.host_trace(f"Depth preview {self.depth_mode} worker exit {code}")
        try:
            if code:raise RuntimeError(self.depth_log.read_text(errors='replace')[-1200:])
            if self.depth_mode=='inference':
                self.depth_cache=self.depth_pending
                actual=self.cached_native_focal()
                if actual:
                    self.depth_focal=actual
                    self.depth_note=f'DP2 estimated/used focal: {actual:.2f} px native. Lock it for SHARP Native and metric calibration.'
                self.reproject_depth(); self.refresh_preview_ui(); return True
            self.host_trace('Before native depth preview display: '+str(self.depth_ply))
            self.display(self.depth_ply,self.depth_node); self.depth_visible=True
            self.host_trace('After native depth preview display and redraw')
            self.depth_note=('3D preview updated from cached depth · redo Depth S before metric calibration.' if not self.focal_matches_depth() else '3D preview up to date.')
            self.status='Depth preview in main scene. Use viewport side/top view.'
        except Exception as e:self.status='Depth preview failed'; self.lines.append('[ERROR] '+str(e))
        self.refresh_preview_ui()
        return True
    def host_trace(self, message):
        # Independent of worker stdout: persists even when native host terminates.
        try:
            root=Path(__file__).resolve().parent/'worker_logs'; root.mkdir(exist_ok=True)
            with (root/'host-completion.log').open('a',encoding='utf-8') as f:
                f.write(time.strftime('%Y-%m-%d %H:%M:%S')+' '+str(message)+'\n'); f.flush()
        except OSError:pass
    def adopt_result_focal(self,job):
        if self.batch or (self.pixel_focal_safe() or 0)>0:return None
        try:
            meta=json.loads((Path(job)/'animation.json').read_text(encoding='utf-8'))
            frames=meta.get('frames') or []
            if not frames:return None
            frame=frames[0]
            if frame.get('focal_source')!='dp2_estimated':return None
            f=float(frame.get('native_focal_px') or 0)
            if not f and self.width and frame.get('width'):
                f=float(frame['focal_px'])*self.width/float(frame['width'])
            if not math.isfinite(f) or f<=0:return None
            self.unit='px';self.focal=format(f,'.9g');self.depth_focal=f
            self.lines.append(f'[INFO] DP2 focal locked from completed stage: {f:.3f} px native')
            return f
        except (OSError,ValueError,KeyError,TypeError,ZeroDivisionError):return None
    def select_hd_result(self,job):
        pointer=job/'hd_refinement.json'
        if not pointer.is_file():return
        try:
            record=json.loads(pointer.read_text(encoding='utf-8')); status=record.get('status')
            if status=='improved':
                path=Path(record['output']).resolve(strict=True)
                if not path.is_relative_to((job/'refinement').resolve()) or path.suffix.lower()!='.ply' or not path.is_file() or path.stat().st_size==0:
                    raise ValueError('Invalid refined PLY path')
                self.import_path=path; self.result_history.append(path); self.status+=' · HD accepted'
            elif status=='failed':self.status+=' · HD failed; base retained'
            else:self.status+=' · HD no improvement; base retained'
        except (OSError,ValueError,TypeError,KeyError) as e:
            self.lines.append('[WARNING] HD result: '+str(e)); self.status+=' · base retained'

    def import_result(self):
        if self.proc or self.depth_proc or not self.import_path:return
        try:
            self.load_gs_snapshot(self.import_path,self.job_stage_label)
        except Exception as e:
            self.lines.append('[ERROR] GS load: '+str(e)); self.status='GS load failed; previous snapshot retained'; self.dirty()
    def revert(self):
        if self.proc or self.depth_proc:return
        try:
            if self.gs_snapshots.can_revert():
                scene=lf.get_scene()
                if scene is None:raise RuntimeError('No active LichtFeld scene')
                record=self.gs_snapshots.revert(scene,self._load_splat_payload)
                self.import_path=record.path
                self.scene_changed(scene)
                self.status=f'Reverted to GS · {record.stage}'
                self.host_trace('GS rollback activated: '+record.node_name)
            elif len(self.result_history)>1:
                self.result_history[-2:]=self.result_history[-2:][::-1]
                self.import_path=self.result_history[-1]; self.status='Previous output selected; Load GS to activate'
        except Exception as e:
            self.lines.append('[ERROR] GS rollback: '+str(e)); self.status='GS rollback failed'
        self.dirty()
    def config(self):
        return {n:getattr(self,n) for n in ("path","focal","sensor_width_mm","quality","model","start","end","step","formats","unit","precision","temporal","window","overlap","near","far","background","max_mp","metric_scale","refine","lens_mode","distortion","cal_a","cal_b","cal_distance","cal_unit","calibration_ref","cal_source","semantic","sampling","grade_profile","point_budget","hd_mode","hd_steps","hd_max_mp")}
    def restore(self,config):
        if config:
            for n,v in config.items():setattr(self,n,v)
        self.inspect(reset_camera=False)
        if config:
            for n in ('metric_scale','cal_a','cal_b','cal_distance','cal_unit','calibration_ref','cal_source','temporal'):
                if n in config:setattr(self,n,config[n])
            if self.calibration_ref:self.cal_status='Restored saved reference' 
    def source_signature(self):
        try:
            if not self.path.strip():return None
            p=Path(self.path); files=sorted(p.iterdir()) if p.is_dir() else [p]
            return tuple((str(f),f.stat().st_size,f.stat().st_mtime_ns) for f in files if f.is_file())
        except OSError:return None
    def filtered(self):
        levels=['DEBUG','INFO','WARNING','ERROR','CRITICAL']; threshold=levels.index(self.level) if self.level in levels else 1
        return '\n'.join(s for s in self.lines if next((i for i,l in enumerate(levels) if '['+l+']' in s),1)>=threshold)
    def dirty(self):
        if self.handle:self.handle.dirty_all()
    def image(self):
        if self.proc or self.depth_proc:return
        p=lf.ui.open_image_dialog(str(Path.home()))
        if p:self.path=str(p); self.inspect()
    def video(self):
        if self.proc or self.depth_proc:return
        p=lf.ui.open_video_file_dialog()
        if p:self.path=str(p); self.inspect()
    def metadata_focal_text(self):
        return format(self.meta_focal,'.12g') if self.meta_focal>0 else ''
    def metadata_status(self):
        if self.preview_loading:return 'Reading metadata…'
        if not self.metadata:return 'Metadata not available'
        if self.meta_focal>0:return 'Metadata found · focal '+('applied automatically' if self.unit=='auto' else 'available (manual override)')
        if self.metadata.get('has_exif'):return 'EXIF found · no usable focal in pixels'
        return 'No usable camera metadata'
    def metadata_details(self):
        m=self.metadata
        camera=' '.join(str(m.get(k) or '') for k in ('make','camera_model')).strip()
        values=[camera,m.get('lens_model') or '']
        for k,fmt in [('focal_mm','{:.4g} mm (physical)'),('focal_eq_mm','{:.4g} mm (35mm eq.)'),('aperture','f/{:.4g}')]:
            if m.get(k):values.append(fmt.format(m[k]))
        if self.meta_focal>0:values.append(m.get('source') or 'Metadata focal')
        return ' | '.join(v for v in values if v)
    def use_metadata(self):
        if self.busy() or self.preview_loading or not self.meta_focal:return
        old=self.pixel_focal_safe(); self.unit='auto'; self.focal=self.metadata_focal_text()
        if old is None or not math.isclose(old,self.meta_focal,rel_tol=1e-8,abs_tol=1e-6):self.camera_edited()
        self.status='Metadata focal applied'; self.refresh_preview_ui()
    def accept_source_metadata(self,m):
        old=self.pixel_focal_safe(); had_metadata=bool(self.metadata)
        self.width=int(m['width']); self.height=int(m['height']); self.metadata=dict(m)
        try:f=float(m.get('focal_px') or 0)
        except (ValueError,TypeError):f=0.
        self.meta_focal=f if math.isfinite(f) and f>0 else 0.
        if self.unit=='auto':self.focal=self.metadata_focal_text()
        # A refresh of the same file may discover changed metadata. Invalidate
        # calibration only if the effective focal actually changed.
        new=self.pixel_focal_safe()
        if had_metadata and (old is None or new is None or not math.isclose(old,new,rel_tol=1e-8,abs_tol=1e-6)):
            self.camera_edited()
    def pixel_focal(self):
        if self.unit=='physical_mm':
            v=float(self.focal); sensor=float(self.sensor_width_mm)
            if not all(math.isfinite(x) and x>0 for x in (v,sensor,self.width)):raise ValueError('Physical focal requires active sensor width')
            return v*self.width/sensor
        return self.meta_focal if self.unit=='auto' else to_pixels(self.focal,self.unit,self.width,self.height)
    def camera_cli_settings(self):
        if self.unit=='auto':return dict(focal=0.,focal_unit='px',sensor_width_mm=None)
        self.pixel_focal()  # validate all manual inputs before starting worker
        return dict(focal=float(self.focal),focal_unit={'physical_mm':'mm','mm':'mm35'}.get(self.unit,self.unit),sensor_width_mm=float(self.sensor_width_mm) if self.unit=='physical_mm' else None)
    def camera_cli_args(self):
        return ['--'+k.replace('_','-')+'='+str(v) for k,v in self.camera_cli_settings().items() if v is not None]
    def focal_source_label(self):
        f=self.pixel_focal_safe() or 0
        if f<=0:return 'DP2 auto estimate' if self.unit=='auto' else 'unavailable'
        if self.unit=='auto':return 'metadata / EXIF'
        return 'manual '+self.unit
    def camera_info(self):
        try:
            f=self.pixel_focal()
            if not f or not self.width: return 'Focal estimated by Depth Pro 2 for stages 02/03 · SHARP Native requires a locked focal' if self.width and self.unit=='auto' else 'Focal / FOV: unavailable'
            return f'{f:.2f} px | H {from_pixels(f,"hfov",self.width,self.height):.2f}° | V {from_pixels(f,"vfov",self.width,self.height):.2f}° | {self.focal_source_label()}'
        except (ValueError,ZeroDivisionError): return 'Invalid focal value'
    def geometry_contract(self):
        try:
            f=self.pixel_focal_safe() or 0
            scale=float(self.metric_scale)
            focal=('%.2f px · %s'%(f,self.focal_source_label())) if f>0 else 'DP2 auto focal for 02/03'
            return f'Camera: {focal} | Scene scale ×{scale:.6g} | scale affects XYZ + Gaussian size only, never focal | SHARP+DP2 injection scale is measured per result (~3.4× expected)'
        except (ValueError,TypeError):return 'Invalid geometry contract'
    def can_run(self,quality_override=None,formats_override=None,hd_mode_override=None,ignore_calibration=False):
        try:
            q=quality_override or self.quality
            fmts=formats_override or self.formats
            hd=self.hd_mode if hd_mode_override is None else hd_mode_override
            f=self.pixel_focal()
            near,far=float(self.near),float(self.far)
            if q=='direct' and self.sampling=='surface-native' and (self.source_kind!='image' or self.batch or int(self.point_budget)>5000000 or self.width*self.height>32000000):return False
            if not math.isfinite(float(self.max_mp)) or float(self.max_mp)<0 or not math.isfinite(float(self.metric_scale)) or float(self.metric_scale)<=0:return False
            if not all(math.isfinite(x) and x>=0 for x in (near,far)) or (far and near>=far):return False
            if int(self.point_budget)<1 or not self.lens_valid():return False
            if hd!='off' and q=='direct' and self.source_kind=='image' and not self.batch and 'PLY' in fmts.split(','):
                if hd not in ('color','coverage') or not 1<=int(self.hd_steps)<=100 or not math.isfinite(float(self.hd_max_mp)) or float(self.hd_max_mp)<0:return False
            if self.calibration_ref and not ignore_calibration and (self.batch or q=='original' or self.source_kind!='image' or self.cal_source!=self.source_signature()):return False
            if self.source_kind!='image' and (int(self.start)<0 or int(self.step)<1 or (self.end.strip() and int(self.end)<int(self.start))):return False
            if int(self.window)<1 or int(self.overlap)<0 or (self.temporal=='buffered' and int(self.overlap)>=int(self.window)):return False
            return bool(fmts and self.source_kind and self.width and self.height and self.proc is None and self.depth_proc is None and (not self.batch or self.unit=='auto') and (f>0 or self.unit=='auto'))
        except (ValueError,ZeroDivisionError): return False
    def can_run_stage(self,stage):
        if stage=='sharp':
            return bool((self.pixel_focal_safe() or 0)>0 and self.can_run(quality_override='original',formats_override='PLY',hd_mode_override='off',ignore_calibration=True))
        if stage=='depth_gs':
            return self.can_run(quality_override='direct',formats_override='PLY',hd_mode_override='off')
        if stage=='enhanced':
            return self.can_run(quality_override='enhanced',formats_override='PLY',hd_mode_override='off')
        return self.can_run()
    def inspect(self,reset_camera=True):
        if self.proc or self.depth_proc:return
        self.hide_depth(); self.depth_cache=None; self.invalidate_lens_preview(); self.invalidate_calibration(clear_points=True); self.metric_scale='1'
        self.preview_token+=1; self.preview_uri=''; self.preview_status=''; self.preview_loading=False; self.preview_target=None; self.neighbors=[]; self.width=self.height=0; self.meta_focal=0.; self.metadata={}; self.source_kind=''; self.source_info='No valid source selected'
        if reset_camera:self.unit='auto'
        if self.unit=='auto':self.focal=''
        try:
            if not self.path.strip():raise ValueError('No source')
            p=Path(self.path.strip().strip('"')).resolve(); self.path=str(p)
            if p.is_dir():
                self.neighbors=media_files(p); images=[x for x in self.neighbors if x.suffix.lower() in IMAGES]
                if not images:raise ValueError('Folder sequence requires images; select a video for mixed batch')
                self.source_kind='sequence'; self.temporal='independent'; target=images[0]
            else:
                if not p.is_file() or p.suffix.lower() not in IMAGES|VIDEOS:raise ValueError('Unsupported source')
                self.neighbors=media_files(p.parent); self.source_kind='video' if p.suffix.lower() in VIDEOS else 'image'; self.temporal='buffered'; target=p
            if self.source_kind!='image' and self.sampling=='surface-native': self.sampling='surface'
            if self.source_kind!='image' and self.lens_mode=='brown':
                self.lens_mode='corrected'; self.lines.append('[INFO] Lens correction disabled for video or folder')
            self.status='Reading metadata'; self.request_preview(target)
        except Exception as e:self.status='Select valid input'; self.preview_status=str(e)
        self.dirty()
    def clear(self):self.lines.clear(); self.dirty()
    def compatible_resume(self, force=False):
        try:
            image=self.source_kind=='image'
            settings=dict(start=0 if image else int(self.start), end=None if image or not self.end.strip() else int(self.end), step=1 if image else int(self.step), camera_contract_version=1, **self.camera_cli_settings(), model=self.model, precision=self.precision, temporal=self.temporal, window=int(self.window), overlap=int(self.overlap), max_mp=float(self.max_mp), lens_mode=self.lens_mode, distortion=self.distortion)
            key=(self.path,tuple(settings.items()))
            now=time.monotonic()
            if force or self.resume_lookup!=key or now-self.resume_lookup_time>3:
                self.resume_path=find_resume(self.path,settings)
                self.resume_lookup=key; self.resume_lookup_time=now
            return self.resume_path
        except (ValueError,OSError,TypeError): return None
    def can_resume(self):
        return bool(self.can_run() and not self.batch and self.quality != 'original' and self.compatible_resume())
    def resume(self):
        if self.can_resume() and self.compatible_resume(force=True): self.generate(reuse=True,stage='selected')
    def _stage_config(self,stage):
        cfg=self.config()
        if stage=='sharp':
            cfg.update(quality='original',formats='PLY',semantic='off',hd_mode='off',background='off',calibration_ref='',cal_source=None)
            label='SHARP-native'
        elif stage=='depth_gs':
            cfg.update(quality='direct',formats='PLY',hd_mode='off')
            label='DP2-direct-GS'
        elif stage=='enhanced':
            cfg.update(quality='enhanced',formats='PLY',hd_mode='off')
            label='SHARP+DP2'
        else:
            label={'original':'SHARP-native','direct':'DP2-direct-GS','enhanced':'SHARP+DP2'}.get(cfg['quality'],cfg['quality'])
        return cfg,label
    def generate_sharp_base(self):self.generate(stage='sharp')
    def generate_depth_gs(self):self.generate(stage='depth_gs')
    def generate_selected(self):self.generate(stage='enhanced')
    def generate(self,reuse=False,stage='selected'):
        if not self.can_run_stage(stage):return
        root=Path(__file__).parent; py=worker_python(root)
        if not py.exists():self.status='External worker missing: run setup.ps1'; self.dirty(); return
        if not Path(self.path).exists() or not self.path.strip():self.status='Select valid input'; self.dirty(); return
        cfg,label=self._stage_config(stage)
        self.host_trace(f'Generate stage requested: stage={stage} quality={cfg["quality"]} model={cfg["model"]} max_mp={cfg["max_mp"]} focal_native_px={self.pixel_focal_safe()} focal_source={self.focal_source_label()} scene_scale={cfg["metric_scale"]} reuse={reuse}; active GS retained until successful import')
        self.job_stage=stage; self.job_stage_label=label
        self.resume_requested=bool(reuse and stage=='selected')
        self.cancelled=False; self.job_snapshot=cfg; self.batch_done=0
        self.pending=list(self.neighbors) if self.batch else [Path(self.path)]
        self.batch_total=len(self.pending); self.launch_next()
    def launch_next(self):
        if not self.pending or self.cancelled:return
        root=Path(__file__).parent; py=worker_python(root); source=self.pending.pop(0); self.result_path=None
        cfg=self.job_snapshot
        if self.batch and cfg['unit']!='auto':
            self.pending.clear(); self.status='Folder batch requires Auto focal'; self.dirty(); return
        args=['--quality',cfg['quality'],'--model',cfg['model'],'--start',cfg['start'],'--step',cfg['step'],'--formats',cfg['formats'],'--precision',cfg['precision'],'--temporal',cfg['temporal'],'--window',cfg['window'],'--overlap',cfg['overlap'],'--near',cfg['near'],'--far',cfg['far'],'--background',cfg['background'],'--max-mp',cfg['max_mp'],'--metric-scale',cfg['metric_scale'],'--refine',cfg['refine'],'--lens-mode',cfg['lens_mode'],'--distortion='+cfg['distortion']]
        if cfg['quality']!='original' and self.source_kind=='image' and not self.batch: args+=['--semantic',cfg['semantic']]
        if cfg['end'].strip():args+=['--end',cfg['end']]
        if source.suffix.lower() in IMAGES: args[args.index('--start')+1]='0'; args[args.index('--step')+1]='1'
        if source.suffix.lower() in IMAGES and '--end' in args: del args[args.index('--end'):args.index('--end')+2]
        args+=['--sampling',cfg['sampling'],'--point-budget',cfg['point_budget'],'--grade-profile',cfg['grade_profile']]
        if cfg['hd_mode']!='off' and cfg['quality']=='direct' and self.source_kind=='image' and not self.batch and 'PLY' in cfg['formats'].split(','):
            args+=['--hd-mode',cfg['hd_mode'],'--hd-steps',cfg['hd_steps'],'--hd-max-mp',cfg['hd_max_mp']]
        if cfg.get('calibration_ref'):args+=['--calibration',cfg['calibration_ref']]
        if self.resume_requested: args+=['--resume-depth',str(self.resume_path)]
        env=worker_env(root)
        try:
            logs=root/'worker_logs'; logs.mkdir(exist_ok=True)
            self.log_path=logs/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]+'.log')
            self.log_offset=0; self.log_partial=b''; self.import_path=None; self.progress=Progress(); self.phase_detail='Starting worker'; self.memory_error=''; self.started_at=time.monotonic()
            self.host_trace('Before generation worker launch: '+str(self.log_path))
            with self.log_path.open('wb') as output:
                self.proc=subprocess.Popen([str(py),'-X','faulthandler','-u',str(root/'engine.py'),str(source)]+self.camera_cli_args()+args,stdout=output,stderr=subprocess.STDOUT,cwd=str(root),env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            self.host_trace(f'Generation worker launched: pid={self.proc.pid}, stage={self.job_stage_label}')
            self.status=f'Generating {self.job_stage_label} · {self.batch_done+1}/{self.batch_total}: {source.name}'
            self.lines.append('[INFO] Worker log: '+str(self.log_path))
        except Exception as e:
            self.pending.clear(); self.status='Worker launch failed'; self.lines.append('[ERROR] '+str(e))
        self.dirty()
    def read_worker_log(self,final=False):
        if not self.log_path:return False
        with self.log_path.open('rb') as f:
            f.seek(self.log_offset); data=f.read(65536); self.log_offset=f.tell()
            eof=f.read(1)==b''
        parts=(self.log_partial+data).split(b'\n'); self.log_partial=parts.pop()
        if final and eof and self.log_partial:parts.append(self.log_partial); self.log_partial=b''
        for raw in parts:
            line=raw.decode('utf-8',errors='replace').rstrip()
            previous_phase=self.progress.phase
            if self.progress.update(line):
                if previous_phase!=self.progress.phase:
                    self.phase_detail='Preparing '+self.progress.label
                    self.host_trace('Generation phase: '+str(self.progress.phase))
                if self.progress.complete:self.phase_detail='Stage complete; finalizing'
                continue
            for phrase,detail in [('Running preprocessing','Preparing image'),('Running inference','Neural inference'),('Running postprocessing','Postprocessing Gaussians'),('Loading Depth Pro 2','Loading Depth Pro 2'),('Computing depth','Computing depth'),('Sealing depth cache','Saving depth cache'),('Loading SHARP','Loading SHARP'),('Writing frame','Writing frame exports')]:
                if phrase in line:self.phase_detail=detail;break
            if line.startswith('RuntimeError: DP2 memory preflight refused') or 'CUDA out of memory' in line:
                self.memory_error=line.split('RuntimeError: ',1)[-1][:400]
            if line.startswith('SHARP2_JOB='):self.resume_lookup_time=0
            if line.startswith('SHARP2_RESULT='):self.result_path=line.split('=',1)[1]
            self.lines.append(line[:1000])
        self.lines=self.lines[-200:]
        return bool(parts)
    def full_log_text(self):
        sections=[]
        seen=set()
        def add_file(label,path):
            if not path:return
            try:p=Path(path).resolve()
            except (OSError,ValueError,TypeError):return
            key=str(p).lower()
            if key in seen or not p.is_file():return
            seen.add(key)
            try:text=p.read_text(encoding='utf-8',errors='replace')
            except OSError:return
            sections.append(f'===== {label}: {p} =====\n{text.rstrip()}')
        add_file('GENERATION WORKER LOG',self.log_path)
        add_file('DEPTH PREVIEW WORKER LOG',self.depth_log)
        add_file('HOST COMPLETION LOG',Path(__file__).resolve().parent/'worker_logs'/'host-completion.log')
        # Preserve panel-only diagnostics when no file captured them.
        if self.lines:
            sections.append('===== PANEL SESSION LOG =====\n'+'\n'.join(str(x) for x in self.lines))
        return '\n\n'.join(sections).strip()
    def copy_full_log(self):
        text=self.full_log_text()
        if not text:
            self.copy_log_status='No log available to copy'
            self.dirty();return
        try:
            lf.ui.set_clipboard_text(text)
            self.copy_log_status=f'Copied full log · {len(text):,} characters'
        except (AttributeError,RuntimeError,TypeError) as e:
            self.copy_log_status='Clipboard copy failed: '+str(e)
            self.lines.append('[ERROR] '+self.copy_log_status)
        self.dirty()
    def cancel(self):
        if self.depth_proc and self.depth_proc.poll() is None:self.depth_proc.terminate()
        self.pending.clear()
        if self.proc:
            self.cancelled=True
            if self.proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(self.proc.pid),"/T","/F"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                if self.proc.poll() is None:self.proc.terminate()
            self.status="Cancelling"; self.dirty()
    def on_update(self,doc):
        try:return self._update_impl(doc)
        except Exception:
            self.host_trace('Python on_update exception: '+traceback.format_exc())
            self.status='Panel error; see host-completion.log'
            self.lines.append('[ERROR] '+traceback.format_exc()[-1000:])
    def _update_impl(self,doc):
        changed=self.poll_depth_preview(); finished=False; preview_changed=False; now=time.monotonic()
        while not self.lens_messages.empty():
            token,target,error=self.lens_messages.get_nowait()
            if token!=self.lens_token:continue
            self.lens_status=error or 'Rectified RGB · no neural inference';self.lens_uri='' if error else target.as_uri();changed=True
        while not self.preview_messages.empty():
            token,target,m,error=self.preview_messages.get_nowait()
            if token!=self.preview_token:continue
            changed=True; preview_changed=True; self.preview_loading=False
            if error:self.preview_status=error; self.status='Preview failed'; self.host_trace('Source preview failed: '+str(error)); continue
            self.accept_source_metadata(m); self.preview_uri=target.as_uri(); self.preview_status=Path(self.path).name
            self.source_info=f'{self.width} × {self.height} px | {self.width/self.height:.3f}:1'+m.get('extra',''); self.status='Ready' if self.proc is None else self.status
            self.host_trace('Source preview ready: '+str(target))

        if self.proc is not None:
            code=self.proc.poll()
            try:changed=self.read_worker_log(final=code is not None) or changed
            except OSError as e:self.lines.append('[ERROR] '+str(e)); changed=True
            if code is not None and self.log_path and self.log_offset<self.log_path.stat().st_size:
                if preview_changed:self.refresh_preview_ui()
                elif changed:self.dirty()
                return changed
            if code is not None:
                self.host_trace(f"Worker exit {code}; result={self.result_path!r}; inference process ended before optional GS handoff")
                self.proc=None; changed=True; finished=True
                self.lines.append('[INFO] Worker exit code: '+str(code))
                if code==0 and not self.cancelled and self.result_path:
                    result=Path(self.result_path)
                    files=sorted((result/'PLY').glob('*.ply'))
                    job_formats=(self.job_snapshot or {}).get('formats',self.formats)
                    if (result/'animation.json').is_file() and (not 'PLY' in job_formats.split(',') or (files and all(f.stat().st_size>0 for f in files))):
                        self.import_path=files[0] if files else None
                        if self.import_path:self.result_history.append(self.import_path)
                        try:
                            record=json.loads((result/'animation.json').read_text()).get('calibration')
                            if record:
                                self.metric_scale=str(record['metric_scale'])
                                if self.job_snapshot is not None:self.job_snapshot['metric_scale']=self.metric_scale
                                self.cal_status='Final DP2: %.3f m; scale %.5f'%(record['estimated_m'],record['metric_scale'])
                        except (OSError,ValueError,KeyError,TypeError) as e:self.lines.append('[WARNING] Calibration metadata: '+str(e))
                        self.adopt_result_focal(result)
                        self.batch_done+=1
                        self.status=f'Finished {self.batch_done}/{self.batch_total} - saved to disk'
                        self.select_hd_result(result)
                        self.host_trace('Exports validated; worker VRAM released before GS handoff; PLY='+str(self.import_path))
                        if self.auto_load_gs and self.import_path and not self.batch:
                            try:self.load_gs_snapshot(self.import_path,self.job_stage_label)
                            except Exception as e:
                                self.lines.append('[ERROR] Auto-load GS: '+str(e)); self.status+=' · GS load failed; previous retained'
                        if self.pending:self.launch_next()
                    else:self.pending.clear(); self.status='Incomplete exports'
                else:
                    self.pending.clear(); self.status='Cancelled' if self.cancelled else (getattr(self,'memory_error','') or f'Worker failed ({code}); see log')
        self.lines=self.lines[-200:]
        if self.busy() and self.handle and hasattr(self.handle,'dirty'):self.handle.dirty('elapsed')
        if self.depth_proc or self.preview_loading:self.request_redraw()
        if changed:
            if finished:self.host_trace('Before final RML dirty_all')
            if preview_changed:self.refresh_preview_ui()
            else:self.dirty()
            if finished:self.host_trace('After final RML dirty_all')
        return changed
    def on_unmount(self,doc):
        self.mount_epoch+=1; self.doc=None; self.invalidate_lens_preview()
        self.host_trace('Panel unmount')
        self.hide_depth()
        if self.depth_proc and self.depth_proc.poll() is None:self.depth_proc.kill()
        self.cancel()
        if self.proc:
            try:self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:self.proc.kill(); self.proc.wait()
