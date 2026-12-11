"""Verify the panel's bindings against its RML using a minimal host double.
This is not a test of the actual LichtFeld renderer or event dispatch.
"""
import importlib,importlib.util,sys,tempfile,types,unittest,shutil
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

class Model:
    def __init__(self):self.events={};self.getters={};self.setters={}
    def bind(self,n,g,s):self.getters[n]=g;self.setters[n]=s
    def bind_func(self,n,g):self.getters[n]=g
    def bind_event(self,n,e):self.events[n]=e
    def get_handle(self):return self
    def dirty_all(self):pass
    def create_data_model(self,n):return self

class PanelTests(unittest.TestCase):
    def setUp(self):
        self.pkg='sharp2_host_test'; p=types.ModuleType(self.pkg);p.__path__=[str(Path(__file__).parent)]
        lf=types.ModuleType('lichtfeld');self.copied=[];lf.ui=types.SimpleNamespace(Panel=object,PanelSpace=types.SimpleNamespace(MAIN_PANEL_TAB=1),PanelHeightMode=types.SimpleNamespace(CONTENT=1),set_clipboard_text=self.copied.append)
        self.patcher=patch.dict(sys.modules,{self.pkg:p,'lichtfeld':lf});self.patcher.start()
        self.panel=importlib.import_module(self.pkg+'.panel').Sharp2Panel();self.model=Model();self.panel.on_bind_model(self.model)
    def tearDown(self):
        shutil.rmtree(self.panel.preview_dir,ignore_errors=True);self.patcher.stop()
        for n in list(sys.modules):
            if n.startswith(self.pkg):sys.modules.pop(n,None)
    def test_manual_camera_without_exif(self):
        p=self.panel;p.width=6000;p.height=4000;p.meta_focal=0.
        self.assertEqual(p.camera_cli_settings()['focal'],0.)
        p.unit='physical_mm';p.focal='50';p.sensor_width_mm='36'
        self.assertAlmostEqual(p.pixel_focal(),50*6000/36)
        self.assertIn('--sensor-width-mm=36.0',p.camera_cli_args())
        self.assertIn('--focal-unit=mm',p.camera_cli_args())
        self.assertEqual(p.config()['sensor_width_mm'],'36')
        p.sensor_width_mm=''
        self.assertIsNone(p.pixel_focal_safe())

    def test_all_rml_bindings_exist(self):
        import re
        r=ElementTree.parse(Path(__file__).with_name('panel.rml'))
        for e in r.iter():
            for k,v in e.attrib.items():
                if k.startswith('data-event-'):self.assertIn(v,self.model.events)
                elif k in ('data-value','data-checked','data-attr-src') or k.startswith('data-style-'):self.assertIn(v,self.model.getters)
                elif k in ('data-if','data-attrif-disabled'):
                    var=re.match(r'!?([a-z_]+)',v).group(1);self.assertIn(var,self.model.getters)
            for v in re.findall(r'\{\{\s*(\w+)\s*\}\}',e.text or ''):self.assertIn(v,self.model.getters)
        self.model.events['toggle_camera'](None,None,None); self.assertFalse(self.model.getters['open_camera']()); self.model.events['toggle_camera'](None,None,None);self.assertTrue(self.model.getters['open_camera']())
    def test_calibration_ui_event(self):
        p=self.panel;p.depth_cache=p.preview_dir;p.width=1001;p.height=501;p.depth_optics=(p.lens_mode,p.distortion);p.depth_focal=0.
        self.model.events['pick_a'](None,None,None)
        class Event:
            def current_target(self):return types.SimpleNamespace(absolute_left=100,absolute_top=50,absolute_width=200,absolute_height=100)
            def get_parameter(self,n):return {'mouse_x':'200','mouse_y':'100'}[n]
        self.model.events['pick_cal'](None,Event(),None)
        self.assertEqual(p.cal_a,'500.00,250.00');self.assertEqual(p.cal_pick,'')
        from importlib import import_module
        f=import_module(self.pkg+'.calibration_ui').make_reference
        self.assertEqual(f('0,0','1000,500','300','cm',1001,501),dict(a=[0.,0.],b=[1.,1.],distance_m=3.))
    def test_safe_completion_no_scene_import(self):
        p=self.panel; job=p.preview_dir/'result'; (job/'PLY').mkdir(parents=True)
        ply=job/'PLY'/'000000.ply'; ply.write_bytes(b'ply\n')
        (job/'animation.json').write_text('{"calibration":{"metric_scale":1.01,"estimated_m":1.5}}')
        p.log_path=p.preview_dir/'worker.log'; p.log_path.write_text('SHARP2_RESULT='+str(job)+'\n')
        p.proc=types.SimpleNamespace(poll=lambda:0);p.job_snapshot={};p.batch_total=1;p.auto_import=True
        trace=[];p.host_trace=trace.append
        with patch.object(p,'display',side_effect=AssertionError('native scene call')),patch.object(p,'import_result',side_effect=AssertionError('automatic import')) as importer:
            p.on_update(None);importer.assert_not_called()
        self.assertIsNone(p.proc);self.assertEqual(p.import_path,ply);self.assertEqual(p.batch_done,1)
        self.assertEqual(p.job_snapshot['metric_scale'],'1.01');self.assertIn('saved to disk',p.status)
        self.assertEqual(trace[-2:],['Before final RML dirty_all','After final RML dirty_all'])

    def test_crosses_loupe_and_slider(self):
        p=self.panel;p.depth_cache=p.preview_dir;p.width=1001;p.height=501;p.depth_optics=(p.lens_mode,p.distortion);p.depth_focal=0.
        p.doc=types.SimpleNamespace(get_element_by_id=lambda n:types.SimpleNamespace(absolute_width=200,absolute_height=100))
        class Event:
            def current_target(self):return types.SimpleNamespace(absolute_left=10,absolute_top=20,absolute_width=200,absolute_height=100)
            def get_parameter(self,n):return {'mouse_x':'110','mouse_y':'70'}[n]
        self.model.events['pick_a'](None,None,None)
        self.model.events['hover_cal'](None,Event(),None)
        self.assertTrue(self.model.getters['loupe_visible']());self.assertEqual(self.model.getters['loupe_x'](),'-300.000px')
        self.model.events['pick_cal'](None,Event(),None)
        self.assertTrue(self.model.getters['has_a']());self.assertEqual(self.model.getters['a_left'](),'50.000000%')
        self.assertFalse(self.model.getters['loupe_visible']())
        p.set_value('cal_b','700,250');p.set_value('cal_distance','1.2')
        self.assertTrue(self.model.getters['has_a']());self.assertTrue(self.model.getters['has_b']());self.assertTrue(p.can_calibrate())
        self.model.setters['lens_k1'](-.1);self.assertEqual(p.distortion,'-0.1,0,0,0,0');self.assertIsNone(p.depth_cache);self.assertFalse(self.model.getters['has_a']())
    def test_dp2_preview_exposes_actual_estimated_focal_before_lock(self):
        p=self.panel;p.width=640;p.height=480;p.source_kind='image';p.unit='auto';p.meta_focal=0.;p.focal='';p.depth_optics=(p.lens_mode,p.distortion)
        cache=p.preview_dir/'dp2-cache';cache.mkdir();p.depth_pending=cache
        (cache/'depth_manifest.json').write_text('{"frames":[{"focal_px":400,"native_focal_px":800,"width":320,"height":240}]}')
        p.depth_proc=types.SimpleNamespace(poll=lambda:0,returncode=0);p.depth_mode='inference';p.depth_log=p.preview_dir/'depth.log';p.depth_log.write_text('ok')
        with patch.object(p,'reproject_depth'):
            self.assertTrue(p.poll_depth_preview())
        self.assertEqual(p.depth_focal,800)
        self.assertFalse(p.cal_ready())
        self.assertTrue(self.model.getters['can_preview_focal']())
        self.model.events['preview_focal'](None,None,None)
        self.assertEqual(p.unit,'px');self.assertAlmostEqual(float(p.focal),800)
        self.assertTrue(p.cal_ready())

    def test_sharp_native_requires_locked_focal_but_dp2_can_estimate(self):
        p=self.panel;p.source_kind='image';p.width=640;p.height=480;p.path=str(p.preview_dir/'a.jpg');Path(p.path).touch();p.formats='PLY';p.unit='auto';p.meta_focal=0.;p.focal=''
        self.assertFalse(p.can_run_stage('sharp'))
        self.assertTrue(p.can_run_stage('depth_gs'))
        self.assertTrue(p.can_run_stage('enhanced'))
        self.assertIn('DP2 auto focal',self.model.getters['geometry_contract']())
        p.unit='px';p.focal='500'
        self.assertTrue(p.can_run_stage('sharp'))
        self.assertIn('500.00 px',self.model.getters['geometry_contract']())

    def test_copy_full_log_uses_untruncated_worker_file(self):
        p=self.panel
        p.log_path=p.preview_dir/'worker-full.log'
        payload='first line\n'+('x'*1500)+'\nlast line\n'
        p.log_path.write_text(payload,encoding='utf-8')
        p.lines=['visible truncated line']
        self.model.events['copy_full_log'](None,None,None)
        self.assertEqual(len(self.copied),1)
        copied=self.copied[0]
        self.assertIn('first line',copied);self.assertIn('last line',copied);self.assertIn('x'*1500,copied)
        self.assertIn('GENERATION WORKER LOG',copied)
        self.assertIn('Copied full log',self.model.getters['copy_log_status']())

    def test_progress_log_and_result_history(self):
        p=self.panel;p.log_path=p.preview_dir/'log';p.log_path.write_text('SHARP2_PROGRESS={"phase":"sharp","done":2,"total":4}\n')
        self.assertTrue(p.read_worker_log());self.assertEqual(self.model.getters['progress_width'](),'50%')
        p.result_history=[p.preview_dir/'first.ply',p.preview_dir/'second.ply'];p.import_path=p.result_history[-1]
        with patch.object(p,'display',side_effect=AssertionError('native scene call')):p.revert()
        self.assertEqual(p.import_path,p.preview_dir/'first.ply')

    def test_preview_refresh_on_queue_completion(self):
        p=self.panel; requests=[]; self.model.request_update=lambda:requests.append('update')
        p.host_trace=lambda message:None
        source=p.preview_dir/'source.png'; source.touch()
        with patch(self.pkg+'.panel.threading.Thread') as thread:
            p.request_preview(source)
            thread.return_value.start.assert_called_once()
        token=p.preview_token
        self.assertTrue(self.model.getters['preview_loading']());self.assertFalse(self.model.getters['has_preview']())
        self.assertEqual(requests,['update'])
        target=p.preview_dir/'preview.png';target.touch()
        p.preview_messages.put((token-1,target,dict(width=1,height=1,focal_px=0),None))
        self.assertFalse(p.on_update(None));self.assertTrue(p.preview_loading)
        p.preview_messages.put((token,target,dict(width=640,height=480,focal_px=500),None))
        self.assertTrue(p.on_update(None));self.assertTrue(self.model.getters['has_preview']())
        self.assertEqual(p.preview_uri,target.as_uri());self.assertFalse(p.preview_loading)
        self.assertEqual(requests,['update','update']);self.assertEqual(p.width,640)
        p.cal_a='10,10'
        with patch(self.pkg+'.panel.threading.Thread'):
            self.model.events['refresh_preview'](None,None,None)
        self.assertTrue(p.preview_loading);self.assertEqual(p.cal_a,'10,10')
        p.preview_messages.put((p.preview_token,target,None,'decode error'))
        self.assertTrue(p.on_update(None));self.assertFalse(p.preview_loading)
        self.assertEqual(p.preview_status,'decode error');self.assertTrue(self.model.getters['can_refresh_preview']())

    def test_focal_edit_keeps_scene_and_marks_preview_stale(self):
        p=self.panel;p.depth_cache=p.preview_dir;p.width=1001;p.height=501;p.depth_optics=(p.lens_mode,p.distortion);p.depth_focal=500.;p.unit='px';p.focal='500';p.depth_visible=True
        p.cal_a='10,10';p.cal_b='100,100';p.calibration_ref='{}';p.metric_scale='1.2'
        with patch.object(p,'hide_depth',side_effect=AssertionError('camera edit removed scene')),patch.object(p,'launch_depth_worker',side_effect=AssertionError('live update')):
            p.set_value('focal','');self.assertFalse(p.can_reproject())
            p.set_value('focal','750');self.assertTrue(p.can_reproject())
        self.assertTrue(p.depth_visible);self.assertIn('retained',p.depth_note);self.assertEqual(p.depth_cache,p.preview_dir)
        self.assertEqual(p.cal_a,'10,10');self.assertEqual(p.cal_b,'100,100');self.assertEqual(p.metric_scale,'1');self.assertFalse(p.cal_ready());self.assertTrue(p.cal_image_available());self.assertFalse(p.can_calibrate())
        self.assertFalse(self.model.getters['can_pick_cal']())
        (p.depth_cache/'depth_manifest.json').write_text('{"frames":[{"width":501}]}')
        p.depth_source=p.source_signature()
        with patch.object(p,'launch_depth_worker') as launch:
            p.reproject_depth();launch.assert_called_once();args,mode=launch.call_args.args;self.assertEqual(mode,'projection');self.assertAlmostEqual(float(args[args.index('--focal')+1]),750*501/1001)
        p.depth_proc=types.SimpleNamespace(poll=lambda:0,returncode=0);p.depth_mode='projection'
        with patch.object(p,'display') as display:
            p.poll_depth_preview();display.assert_called_once()
        self.assertIn('updated from cached depth',p.depth_note);self.assertFalse(p.can_calibrate())

    def test_lens_edit_retains_old_scene_but_invalidates_cache(self):
        p=self.panel;p.depth_visible=True;p.depth_cache=p.preview_dir;p.width=1001;p.height=501;p.unit='px';p.focal='500';p.depth_focal=500.;p.lens_mode='brown';p.depth_optics=(p.lens_mode,p.distortion);p.cal_a='20,20'
        with patch.object(p,'hide_depth',side_effect=AssertionError('lens edit removed scene')):
            p.set_value('focal','600');self.assertFalse(p.can_reproject());self.assertFalse(p.cal_image_available());self.assertEqual(p.cal_a,'')
            p.set_lens('k1',-.1)
        self.assertTrue(p.depth_visible);self.assertIsNone(p.depth_cache);self.assertIn('redo Depth S',p.depth_note)

    def test_equivalent_unit_switch_keeps_calibration(self):
        p=self.panel;p.depth_visible=True;p.width=1000;p.height=500;p.depth_cache=p.preview_dir;p.depth_optics=(p.lens_mode,p.distortion);p.unit='px';p.focal='500';p.depth_focal=500.;p.metric_scale='1.2';p.calibration_ref='{}'
        p.set_value('unit','hfov');self.assertTrue(p.cal_ready());self.assertEqual(p.metric_scale,'1.2');self.assertEqual(p.depth_note,'')

    def test_depth_completion_returns_true_and_refreshes_without_tab(self):
        p=self.panel; requests=[]; trace=[]
        self.model.request_update=lambda:requests.append('model')
        p.host_trace=trace.append
        p.depth_proc=types.SimpleNamespace(poll=lambda:0,returncode=0)
        p.depth_mode='projection';p.depth_ply=p.preview_dir/'depth.ply'
        with patch.object(p,'display') as display, patch.object(p,'request_redraw') as redraw:
            self.assertTrue(p.on_update(None))
            display.assert_called_once_with(p.depth_ply,p.depth_node)
            redraw.assert_called()
        self.assertTrue(p.depth_visible);self.assertIsNone(p.depth_proc)
        self.assertEqual(requests,['model']);self.assertIn('After native depth preview display and redraw',trace)
        self.assertFalse(p.on_update(None))

    def test_depth_inference_advances_to_projection(self):
        p=self.panel;p.depth_proc=types.SimpleNamespace(poll=lambda:0,returncode=0)
        p.depth_mode='inference';p.depth_pending=p.preview_dir/'cache';p.host_trace=lambda _:None
        with patch.object(p,'reproject_depth') as reproject:
            self.assertTrue(p.on_update(None));reproject.assert_called_once()
        self.assertEqual(p.depth_cache,p.depth_pending)

    def test_native_scene_notify_and_redraw(self):
        from unittest.mock import Mock
        p=self.panel; scene=Mock()
        with patch.object(p,'request_redraw') as redraw:
            p.scene_changed(scene);scene.notify_changed.assert_called_once();scene.invalidate_cache.assert_not_called();redraw.assert_called_once()
        fallback=types.SimpleNamespace(invalidate_cache=Mock())
        with patch.object(p,'request_redraw') as redraw:
            p.scene_changed(fallback);fallback.invalidate_cache.assert_called_once();redraw.assert_called_once()

    def test_worker_wake_dispatches_on_ui_and_rejects_stale_mount(self):
        p=self.panel;doc=object();p.doc=doc;p.mount_epoch=1;callbacks=[]
        lf=sys.modules['lichtfeld'];lf.ui.schedule_on_ui_thread=callbacks.append
        with patch.object(p,'on_update') as update,patch.object(p,'refresh_preview_ui') as refresh:
            p.wake_ui(1);update.assert_not_called();refresh.assert_not_called()
            callbacks.pop()();update.assert_called_once_with(doc);refresh.assert_called_once()
            p.wake_ui(1);p.mount_epoch=2;callbacks.pop()()
            self.assertEqual(update.call_count,1)
            p.wake_ui(2);p.doc=None;callbacks.pop()()
            self.assertEqual(update.call_count,1)

    def test_depth_worker_wait_schedules_completion(self):
        from unittest.mock import Mock
        p=self.panel;p.mount_epoch=4;proc=types.SimpleNamespace(wait=Mock(return_value=0))
        with patch.object(p,'wake_ui') as wake,patch(self.pkg+'.panel.threading.Thread') as thread:
            p.watch_depth_worker(proc);thread.return_value.start.assert_called_once()
            thread.call_args.kwargs['target']();proc.wait.assert_called_once();wake.assert_called_once_with(4)

    def test_hd_result_selection_and_base_revert(self):
        import json
        p=self.panel;job=p.preview_dir/'job';base=job/'PLY'/'000000.ply';base.parent.mkdir(parents=True);base.write_bytes(b'base')
        refined=job/'refinement'/'run'/'000000.ply';refined.parent.mkdir(parents=True);refined.write_bytes(b'candidate')
        p.import_path=base;p.result_history=[base];p.status='Finished'
        (job/'hd_refinement.json').write_text(json.dumps({'status':'improved','output':str(refined)}))
        p.select_hd_result(job);self.assertEqual(p.import_path,refined);self.assertIn('HD accepted',p.status)
        p.revert();self.assertEqual(p.import_path,base)
        (job/'hd_refinement.json').write_text(json.dumps({'status':'improved','output':str(base)}))
        p.select_hd_result(job);self.assertEqual(p.import_path,base);self.assertIn('base retained',p.status)
    def test_hd_controls_context(self):
        p=self.panel;p.quality='direct';p.source_kind='image';p.formats='PLY';self.assertTrue(self.model.getters['hd_available']())
        self.model.setters['hd_mode']('coverage');self.assertEqual(p.hd_mode,'coverage');self.assertEqual(p.config()['hd_mode'],'coverage')
        p.source_kind='video';self.assertFalse(self.model.getters['hd_available']());p.source_kind='image';p.batch=True;self.assertFalse(self.model.getters['hd_available']())

    def test_metadata_auto_fill_and_manual_override(self):
        p=self.panel; p.host_trace=lambda _:None; target=p.preview_dir/'thumb.png';target.touch()
        p.preview_loading=True
        self.assertIn('Reading',self.model.getters['metadata_status']())
        m=dict(width=4160,height=6240,focal_px=9186.666666666666,has_exif=True,focal_mm=35,focal_eq_mm=53,lens_model='XF35mmF2 R WR',aperture=2)
        p.preview_messages.put((p.preview_token,target,m,None)); self.assertTrue(p.on_update(None))
        self.assertEqual(p.unit,'auto');self.assertAlmostEqual(float(self.model.getters['focal']()),m['focal_px'],places=6)
        self.assertIn('applied automatically',p.metadata_status());self.assertIn('35 mm (physical)',p.metadata_details());self.assertIn('53 mm (35mm eq.)',p.metadata_details())
        self.assertTrue(self.model.getters['focal_input_disabled']());self.assertNotIn('inspect',self.model.events)
        p.set_value('unit','mm');self.assertAlmostEqual(float(p.focal),53,places=5)
        p.set_value('focal','50');self.assertFalse(self.model.getters['focal_input_disabled']())
        p.accept_source_metadata(m);self.assertEqual(p.focal,'50');self.assertIn('manual override',p.metadata_status())
        p.calibration_ref='{}';p.metric_scale='1.2';p.depth_visible=True
        with patch.object(p,'hide_depth',side_effect=AssertionError('camera edit removed scene')):
            self.model.events['use_metadata'](None,None,None)
        self.assertEqual(p.unit,'auto');self.assertEqual(p.metric_scale,'1');self.assertTrue(p.depth_visible)
        p.metric_scale='1.2';p.calibration_ref='{}'
        self.model.events['use_metadata'](None,None,None);self.assertEqual(p.metric_scale,'1.2')

    def test_new_source_resets_manual_but_restore_preserves(self):
        p=self.panel; path=p.preview_dir/'image.jpg';path.touch();p.path=str(path)
        p.unit='mm';p.focal='50'
        with patch.object(p,'hide_depth'),patch.object(p,'request_preview'):
            p.inspect();self.assertEqual(p.unit,'auto');self.assertEqual(p.focal,'')
            saved=p.config();saved.update(unit='mm',focal='55')
            p.restore(saved);p.accept_source_metadata(dict(width=4160,height=6240,focal_px=9186.666666666666))
        self.assertEqual(p.unit,'mm');self.assertEqual(p.focal,'55')

    def test_missing_metadata_keeps_auto_estimation(self):
        p=self.panel;p.accept_source_metadata(dict(width=640,height=480,focal_px=0,has_exif=True,focal_mm=35))
        self.assertEqual(p.focal,'');self.assertEqual(p.pixel_focal(),0)
        self.assertFalse(self.model.getters['can_use_metadata']());self.assertIn('no usable focal',p.metadata_status())
        self.assertIn('estimated by Depth Pro 2',p.camera_info())
        p.quality='original';self.assertIn('requires a locked focal',p.camera_info());self.assertFalse(p.can_run_stage('sharp'))

    def test_generate_preserves_native_preview_and_safe_default(self):
        p=self.panel; self.assertEqual(p.max_mp,'4'); p.depth_visible=True
        source=p.preview_dir/'photo.jpg'; source.touch();p.path=str(source)
        with patch.object(p,'can_run',return_value=True),patch.object(p,'hide_depth',side_effect=AssertionError('native preview removed')),patch(self.pkg+'.panel.worker_python',return_value=source),patch.object(p,'launch_next') as launch,patch.object(p,'host_trace'):
            p.generate();launch.assert_called_once()
        self.assertTrue(p.depth_visible);self.assertEqual(p.job_snapshot['max_mp'],'4'); self.assertEqual(p.pending,[source])
