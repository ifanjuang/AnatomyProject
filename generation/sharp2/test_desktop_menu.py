"""Opt-in real Tk widget/worker smoke test (not a Windows viewer launch)."""
import os
import time
import sys
import pytest
from pathlib import Path
from unittest.mock import patch

pytestmark=pytest.mark.skipif(os.environ.get('STABLESPLAT_GUI_TEST')!='1',reason='requires a real Tk display (e.g. xvfb-run)')


def test_prepare_and_launch_menu(tmp_path, monkeypatch):
    import tkinter as tk
    import desktop_menu as m
    root=tk.Tk();root.withdraw();monkeypatch.setattr(m,'CONFIG',tmp_path/'config.json')
    job=tmp_path/'Job with spaces';(job/'PLY').mkdir(parents=True);ply=job/'PLY'/'000000.ply';ply.write_bytes(b'test placeholder')
    marker='SHARP2_RESULT='+str(job)
    try:
        menu=m.Menu(root);menu.backend.set('unity');menu.mode.set('vr');menu.source.set('example.jpg');menu.vr.set('Viewer with spaces.exe');menu.auto.set(True)
        with patch.object(m,'prepare_command',return_value=[sys.executable,'-c','import time; print('+repr(marker)+', flush=True); time.sleep(.15)']),patch.object(m,'launch_viewer') as launch:
            menu.prepare();assert menu.proc is not None
            assert str(menu.open_button.cget('state'))=='disabled'
            menu.open();launch.assert_not_called()
            deadline=time.monotonic()+8
            while menu.proc is not None and time.monotonic()<deadline:
                root.update();time.sleep(.02)
            assert menu.proc is None and launch.call_count==1
            assert launch.call_args.args[0].path==ply
            assert launch.call_args.args[2:] == ('vr','unity')
            assert 'Viewer process started' in menu.status.get()
            assert marker in menu.log.get('1.0','end')
    finally:root.destroy()


def test_unreal_menu(tmp_path,monkeypatch):
    import tkinter as tk
    import desktop_menu as m
    root=tk.Tk();root.withdraw();monkeypatch.setattr(m,'CONFIG',tmp_path/'config.json')
    p=tmp_path/'a.ply';p.write_bytes(b'ply')
    try:
        menu=m.Menu(root);menu.backend.set('unreal');menu.mode.set('desktop');menu.ue.set('UE Player.exe');menu.result.set(str(p))
        with patch.object(m,'launch_viewer') as launch:
            menu.open();launch.assert_called_once();assert launch.call_args.args[1:]==('UE Player.exe','desktop','unreal')
        import json
        assert json.loads(m.CONFIG.read_text())['backend']=='unreal'
    finally:root.destroy()


def test_manager_discovery_and_explicit_async(tmp_path,monkeypatch):
    import tkinter as tk
    import desktop_menu as m
    root=tk.Tk();root.withdraw();monkeypatch.setattr(m,'CONFIG',tmp_path/'config.json')
    monkeypatch.delenv('STABLESPLAT_UE_VIEWER',raising=False);monkeypatch.delenv('STABLESPLAT_VIEWER_UE',raising=False)
    folder=tmp_path/'asset';folder.mkdir();(folder/'a.ply').write_bytes(b'ply');(folder/'b.ply').write_bytes(b'ply')
    binary=tmp_path/'Windows'/'Splatviewer'/'Binaries'/'Win64';binary.mkdir(parents=True);exe=binary/'Splatviewer.exe';exe.write_bytes(b'game')
    try:
        menu=m.Menu(root);assert menu.backend.get()=='unreal' and menu.mode.get()=='desktop'
        menu.show_manager();dialog=menu.manager;menu.ue_build_root.set(str(tmp_path));dialog.detect();assert dialog.selected.get()==str(exe)
        dialog.use();assert menu.ue.get()==str(exe) and not menu.ue_async.get()
        menu.ue_async.set(True);menu.ue.set(str(exe));assert not menu.ue_async.get()
        menu.ue_async.set(True);menu.result.set(str(folder))
        with patch.object(m,'launch_viewer') as launch:
            menu.open();launch.assert_called_once();assert launch.call_args.kwargs=={'async_ply':True}
        dialog.close();assert menu.manager is None
    finally:root.destroy()


def test_multiview_button(tmp_path,monkeypatch):
    import tkinter as tk
    import desktop_menu as m
    root=tk.Tk();root.withdraw();monkeypatch.setattr(m,'CONFIG',tmp_path/'config.json')
    ply=tmp_path/'splat.ply';ply.write_bytes(b'ply');seen=[];real=m.subprocess.Popen
    def fake(args,**kw):
        seen.append(args);return real([sys.executable,'-c','print('+repr('SHARP2_RESULT='+str(ply))+')'],**kw)
    try:
        menu=m.Menu(root);menu.source.set(str(tmp_path/'tour.mp4'));menu.output_root.set('');menu.multiview();assert menu.proc is None
        menu.output_root.set(str(tmp_path));menu.equirect.set(True)
        with patch.object(m.subprocess,'Popen',fake):menu.multiview()
        assert seen[0][2]==str(m.MULTIVIEW) and seen[0][-1]=='--360'
        deadline=time.monotonic()+8
        while menu.proc is not None and time.monotonic()<deadline:
            root.update();time.sleep(.02)
        assert menu.selection.path==ply.resolve() and str(menu.multi_button.cget('state'))=='normal'
    finally:root.destroy()
