"""Focused actual Windows player navigation checks, exclusively in temporary state."""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from contextlib import ExitStack
from unittest.mock import patch
from copy import deepcopy
import json,os,sys,traceback
ROOT=Path(__file__).resolve().parents[1]

def image_name(path):
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)

sys.path.insert(0,str(ROOT))

def source_hashes():
    paths=list((ROOT/'rouge').glob('*.py'))+[Path(__file__).resolve(),ROOT/'scripts/verify_full_available.py']
    paths += [p for p in (ROOT/'third_party/qframelesswindow').rglob('*') if p.is_file() and (p.suffix in ('.py','.qrc','.svg') or p.name in ('LICENSE','COPYING','NOTICE.md'))]
    paths.append(ROOT/'pyproject.toml')
    paths+=list((ROOT/'tests').glob('test_player*py'))
    paths+=list((ROOT/'scripts').glob('verify_player*py'))
    paths+=list((ROOT/'rouge/data/part-icons').glob('*.png'))
    paths+=list((ROOT/'rouge/data/map-art').glob('*'))+list((ROOT/'rouge/data/map-event-art').glob('*'))
    paths+=[p for p in (ROOT/'rouge/data/player-theme').rglob('*')if p.is_file()]
    paths+=[ROOT/'research/public-statistics-388/nodes.json']
    paths+=[ROOT/'scripts/update_cloud_index.py',ROOT/'research/public-reference-391/snapshot.json']
    paths+=list((ROOT/'research/public-compendium-413').glob('*'))
    paths+=[ROOT/'rouge/data/enemy-portrait-supplement-433.json',ROOT/'rouge/data/current-enemies/enemy_1250_lyengs_2.png']
    return {p.relative_to(ROOT).as_posix():sha256(p.read_bytes()).hexdigest()for p in sorted(set(paths))}

def run(section,receipt):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    import win32gui,win32process
    from rouge import app as a
    from rouge.platform import chat, win32_windows
    from rouge.ui import chat_workspace, player_compact
    from rouge.ui.player_workspace import GROUPS
    from rouge.ui.web_host import ensure_rouge_scheme_registered
    from rouge.vision.capture import GameCapture
    receipt=Path(receipt).resolve();assert not receipt.exists();receipt.parent.mkdir(parents=True,exist_ok=True)
    before=source_hashes();checks=[];calls={k:0 for k in('game_connect','capture','next_frame','desktop_start','desktop_request','provider_chat','credential_read')}
    def require(value,label):
        if not value:raise AssertionError(label)
        if label not in checks:checks.append(label)
    def forbidden(key):
        def f(*args,**kwargs):calls[key]+=1;raise AssertionError('Forbidden real operation: '+key)
        return f
    ensure_rouge_scheme_registered()
    gui=QApplication.instance()or QApplication([]);window=None;failure=None;images=[]
    try:
        require(sys.platform=='win32'and gui.platformName()=='windows','real_Windows_QPA')
        with TemporaryDirectory(prefix=f'rouge-player{section}-')as folder,ExitStack()as stack:
            tmp=Path(folder)
            for key,value in {'ROOT':tmp,'SETTINGS':tmp/'settings.json','OPERATOR_STATE':tmp/'operators.json','RUN_STATE':tmp/'run.json'}.items():stack.enter_context(patch.object(a,key,value))
            stack.enter_context(patch.object(player_compact,'PACKAGE_PROJECT_ROOT',tmp))
            backend=a.DesktopBackend;stack.enter_context(patch.object(a,'DesktopBackend',lambda _path,callback:backend(tmp/'chat',callback)))
            stack.enter_context(patch.object(a,'list_game_windows',return_value=[]))
            stack.enter_context(patch.object(win32_windows,'list_game_windows',return_value=[]))
            stack.enter_context(patch.object(a.VisionClient,'start',side_effect=forbidden('game_connect')))
            for name,key in [('connect','game_connect'),('capture','capture'),('next_frame','next_frame')]:stack.enter_context(patch.object(GameCapture,name,side_effect=forbidden(key)))
            for name,key in [('start','desktop_start'),('request','desktop_request')]:stack.enter_context(patch.object(backend,name,side_effect=forbidden(key)))
            stack.enter_context(patch.object(chat,'stream_chat',side_effect=forbidden('provider_chat')));stack.enter_context(patch.object(chat_workspace,'read_key',side_effect=forbidden('credential_read')))
            from rouge.data_ref import public_node_statistics
            calls['public_statistics_read']=0
            stack.enter_context(patch.object(public_node_statistics,'fetch',side_effect=forbidden('public_statistics_read')))
            from rouge.data_ref import public_archive
            calls['public_reference_read']=0
            stack.enter_context(patch.object(public_archive,'fetch',side_effect=forbidden('public_reference_read')))
            window=a.MainWindow()
            # Historical scenarios explicitly exercise the retained manual-save
            # mode. Section 420 verifies automatic saving separately.
            if section<420:window.player_notes.autosave.setChecked(False)
            window.setWindowTitle(f'第{section}节 · 玩家界面隔离验证');window.resize(1100,790);window.show();gui.processEvents()
            h=int(window.winId());require(win32gui.IsWindowVisible(h)and win32process.GetWindowThreadProcessId(h)[1]==os.getpid(),'visible_owned_native_window')
            state=deepcopy(window.run.state);ws=window.centralWidget()
            require(tuple(ws.tabText(i)for i in range(ws.count()))==GROUPS,'five_player_groups_only')
            panel=window.reference_panel('relics');gui.processEvents();require(ws.currentWidget()is panel,'exact_reference_navigation')
            require(not ws.developer_dialog.isVisible(),'development_tools_not_default_visible')
            panel.search.setText('支援');query=panel.search.text()
            ws.setCurrentWidget(window.exploration_map_tab);ws.setCurrentWidget(panel);gui.processEvents()
            require(panel.search.text()==query,'reference_query_survives_page_switch')
            require(window.run.state==state,'navigation_does_not_modify_run')
            # Later sections install one focused acceptance extension alongside the feature.
            from tests.acceptance import player_acceptance
            player_acceptance.check(section,window,gui,require)
            require(all(x==0 for x in calls.values()),'all_seven_external_operations_zero')
            require(window.run.state==state,'feature_does_not_reset_run')
            from PySide6.QtTest import QTest
            QTest.qWait(120);gui.processEvents()
            shot=receipt.with_suffix('.png');shot_target=getattr(window,'player_validation_target',None) or (window.compact_window.team_popup if section==396 else window.compact_window.scene_popup if section==395 else window.compact_window.inventory_popup if section==394 else window.compact_window.settings_popup if section==393 else window.compact_window.map_popup if section==392 else window.player_notes if section==387 else window.public_statistics if section==388 else window.compact_window if section in (389,390,391) else window)
            if section>=396:
                feature_handle=int(shot_target.window().winId())
                require(shot_target.isVisible() and win32gui.IsWindowVisible(feature_handle)and win32process.GetWindowThreadProcessId(feature_handle)[1]==os.getpid(),'visible_owned_actual_feature_native_window')
            assert shot_target.grab().save(str(shot))
            images.append({'file':image_name(shot),'sha256':sha256(shot.read_bytes()).hexdigest()})
            if section==445:
                require(not window.player_source_map_image.isNull(),'sources445_actual_map_image_was_captured_before_temporary_state_restored')
                mapped=receipt.with_name('source-type-map.png');assert window.player_source_map_image.save(str(mapped))
                images.append({'file':image_name(mapped),'sha256':sha256(mapped.read_bytes()).hexdigest()})
            if section==444:
                window.compact_window.inventory_popup.panel.hover_card.dismiss()
                require(window.open_item_reference('rogue_6_relic_legacy_1'),'item444_full_reader_screenshot_uses_exact_reference')
                window.compact_window.open_full();gui.processEvents();reader=window.reference_panel('relics',activate=False)
                require(reader.isVisible()and reader.map_image.isHidden(),'item444_full_reader_screenshot_has_no_empty_map')
                reading=receipt.with_name('full-item-reader.png');assert reader.grab().save(str(reading))
                images.append({'file':image_name(reading),'sha256':sha256(reading.read_bytes()).hexdigest()})
            if section==442:
                replay=window.compact_window.replay_popup.panel
                replay.tabs.setCurrentWidget(replay.resources);gui.processEvents()
                limits=receipt.with_name('resource-capacity-detail.png');assert shot_target.grab().save(str(limits))
                images.append({'file':image_name(limits),'sha256':sha256(limits.read_bytes()).hexdigest()})
            if section==413:
                detail=shot_target.panel.detail;detail.verticalScrollBar().setValue(detail.verticalScrollBar().maximum());gui.processEvents()
                lower=receipt.with_name('acquisition-and-limits.png');assert shot_target.grab().save(str(lower))
                images.append({'file':image_name(lower),'sha256':sha256(lower.read_bytes()).hexdigest()})
            if section==412:
                idle=receipt.with_name('toolbar-idle.png');assert window.player_idle_toolbar_image.save(str(idle))
                images.append({'file':image_name(idle),'sha256':sha256(idle.read_bytes()).hexdigest()})
            if section==411:
                notes=window.player_notes;notes.discard();notes.show();gui.processEvents();QTest.qWait(60)
                require(win32gui.IsWindowVisible(int(notes.winId()))and win32process.GetWindowThreadProcessId(int(notes.winId()))[1]==os.getpid(),'visible_owned_actual_note_editor_native_window')
                editor=receipt.with_name('note-editor.png');assert notes.grab().save(str(editor))
                images.append({'file':image_name(editor),'sha256':sha256(editor.read_bytes()).hexdigest()});notes.close();gui.processEvents()
            if section==408:
                card=receipt.with_name('statistics-card.png');assert window.compact_window.replay_popup.panel.statistics.card_controls.card.grab().save(str(card))
                images.append({'file':image_name(card),'sha256':sha256(card.read_bytes()).hexdigest()})
            if section==394:
                hover=receipt.with_name('item-hover.png');assert window.compact_window.inventory_popup.panel.hover_card.grab().save(str(hover))
                images.append({'file':image_name(hover),'sha256':sha256(hover.read_bytes()).hexdigest()})
            if section==392:
                hover=receipt.with_name('node-hover.png');assert window.compact_window.map_popup.panel.hover_card.grab().save(str(hover))
                images.append({'file':image_name(hover),'sha256':sha256(hover.read_bytes()).hexdigest()})
            if section==391:
                detail=receipt.with_name('public-reference.png');assert window.public_archive.grab().save(str(detail))
                images.append({'file':image_name(detail),'sha256':sha256(detail.read_bytes()).hexdigest()})
            if section==391:
                preview=receipt.with_name('map-preview.png');assert window.compact_window.map_popup.grab().save(str(preview))
                images.append({'file':image_name(preview),'sha256':sha256(preview.read_bytes()).hexdigest()})
                window.compact_window.map_popup.panel.details_toggle.setChecked(True);gui.processEvents()
                drawer=receipt.with_name('map-node-details.png');assert window.compact_window.map_popup.grab().save(str(drawer))
                images.append({'file':image_name(drawer),'sha256':sha256(drawer.read_bytes()).hexdigest()})
            window.close();gui.processEvents();require(not window.isVisible(),'normal_owned_window_close')
            if section==393:require(window.compact_window.hotkey.binding is None,'owner_exit_unregisters_global_hotkey')
            window=None
    except Exception:
        failure=traceback.format_exc()
    finally:
        if window is not None:window.close();gui.processEvents()
    after=source_hashes();passed=failure is None and before==after
    result={'section':section,'passed':passed,'checks':checks,'unique_checks':len(checks),'qpa':gui.platformName(),'process_id':os.getpid(),'verification_window_closed':window is None,'qt_validation_mode':'native processEvents; real Python component exit observed by outer retained Popen',
        'source_sha256_before':before,'source_sha256_after':after,'source_drift':before!=after,
        'external_operation_attempts':calls,'screenshots':images,'failure':failure,
        'temporary_state_only':True,'private_contents_read_copied_or_restored':False,
        'game_operated':False,'chat_sent':False,'full_suite_rerun':False,
        'historical_full_receipt':'verification/full-380/summary.json','old_full_proves_current_UI':False}
    receipt.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps({'section':section,'passed':passed,'unique_checks':len(checks),'failure':failure},ensure_ascii=False))
    return 0 if passed else 1
