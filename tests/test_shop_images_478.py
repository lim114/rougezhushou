import json

import pytest

from rouge.storage.run_state import RunState
from rouge.ui.player_history_store import RunHistoryStore


def test_shop_images_are_current_run_only(tmp_path):
    local = tmp_path / '.local'
    store = local / 'shop-images'
    stale = store / ('0' * 64)
    stale.mkdir(parents=True)
    (stale / 'old.png').write_bytes(b'old')
    unrelated = store / 'other'
    unrelated.mkdir()
    (unrelated / 'preserve.png').write_bytes(b'preserve')
    run = RunState(local / 'run-state.json')
    assert not stale.exists()
    assert (unrelated / 'preserve.png').read_bytes() == b'preserve'
    run_id = run.state['id']
    images = run.shop_images
    at = run.state['started_at'] + 1
    items = [{'id': 'relic_a', 'name': '藏品甲', 'price': 8}]
    first = images.save(run_id, at, b'frame', items, zone_id='zone_1')
    assert first.path.read_bytes() == b'frame'
    assert first.items == tuple(items)
    assert images.save(run_id, at + 1, b'hover frame', items, zone_id='zone_1') is None
    changed = [{'id': 'relic_a', 'name': '藏品甲', 'price': 9}]
    second = images.save(run_id, at + 2, b'next shelf', changed, zone_id='zone_1')
    assert second.path != first.path
    third = images.save(run_id, at + 3, b'frame', items, zone_id='zone_2')
    assert third.path != first.path
    run.state['last_read'] = at
    run.file.write_text(json.dumps(run.state), encoding='utf-8')
    reopened = RunState(run.file)
    assert reopened.shop_images.records() == (first, second, third)
    archive = RunHistoryStore(local / 'run-history').archive(reopened.state)
    assert 'shop-images' not in archive.read_text(encoding='utf-8')
    reopened.reset()
    assert not first.path.parent.exists()
    assert (unrelated / 'preserve.png').read_bytes() == b'preserve'
    assert reopened.shop_images.records() == ()
    assert reopened.shop_images.save(run_id, at + 3, b'late', changed) is None


def test_transit_shop_frame_stays_unsettled(monkeypatch):
    import numpy as np
    from rouge.vision import frame_buffer

    now = [10.]
    monkeypatch.setattr(frame_buffer.time, 'monotonic', lambda: now[0])
    buffer = frame_buffer.FrameBuffer(settle_seconds=.12)
    transient = np.full((180, 320, 3), 30, np.uint8)
    settled = np.full((180, 320, 3), 210, np.uint8)
    buffer.offer(transient, 10.)
    first = buffer.take(force=True)
    assert not buffer.scene_settled(first)
    now[0] = 10.05
    buffer.offer(settled, 10.05)
    second = buffer.take(force=True)
    now[0] = 10.25
    assert not buffer.scene_settled(first)
    assert buffer.scene_settled(second)


def test_corrupt_run_file_keeps_originals_until_explicit_reset(tmp_path):
    file = tmp_path / 'run-state.json'
    original = RunState(file)
    png = original.shop_images.save(original.state['id'], original.state['started_at'],
                                    b'original', []).path
    file.write_text('{broken', encoding='utf-8')

    uncertain = RunState(file)
    assert uncertain.preserve_unreadable
    assert uncertain.shop_images.records() == ()
    assert png.read_bytes() == b'original'

    uncertain.reset()
    assert not png.parent.exists()


@pytest.mark.parametrize('title', ['秘境行商', '诡意行商'])
def test_named_shop_can_keep_original_with_unread_goods(title):
    from rouge.vision.player_shop_hover import shop_snapshot

    texts = [title, '当前余额', '价格', '价格']
    raw = [[[(0, i * 20), (140, i * 20), (140, i * 20 + 15), (0, i * 20 + 15)],
            text, .99] for i, text in enumerate(texts)]
    result = shop_snapshot(raw, (720, 1280, 3), allow_unread=True)
    assert result['shop_title'] == title
    assert result['items'] == [] and not result['complete']
    assert shop_snapshot(raw[:1], (720, 1280, 3), allow_unread=True) is None

def test_locked_old_directory_does_not_block_reset_or_other_cleanup(tmp_path, monkeypatch):
    import shutil
    run = RunState(tmp_path/'state.json')
    images = run.shop_images
    old = run.state['id']
    image = images.save(old, 1, b'old', []).path
    other = images.root/('a'*64)
    other.mkdir()
    remove = shutil.rmtree
    def locked(path):
        assert images.records() == () and images._run_id != old
        if path == image.parent:
            raise PermissionError('occupied')
        remove(path)
    with monkeypatch.context() as patch:
        patch.setattr('rouge.storage.shop_images.rmtree', locked)
        run.reset()
    assert run.state['id'] != old and images.cleanup_errors == ['occupied']
    assert not other.exists() and image.exists() and not images.records()
    assert images.save(old, 2, b'late', []) is None
    run.reset()
    assert not image.exists() and not images.cleanup_errors


@pytest.mark.parametrize('failure', ['.json', '.png', None])
def test_publish_metadata_before_image(tmp_path, monkeypatch, failure):
    from pathlib import Path
    from rouge.storage.shop_images import ShopImages
    images = ShopImages(tmp_path, 'run')
    order = []
    replace = Path.replace
    def publish(src, target):
        assert src.suffix == '.pending'
        order.append(target.suffix)
        if target.suffix == failure:
            raise OSError('occupied')
        return replace(src, target)
    monkeypatch.setattr(Path, 'replace', publish)
    if failure:
        with pytest.raises(OSError, match='occupied'):
            images.save('run', 1, b'image', [])
        assert not list(tmp_path.rglob('*.png'))
    else:
        images.save('run', 1, b'image', [])
    assert order == (['.json'] if failure == '.json' else ['.json','.png'])
    assert not list(tmp_path.rglob('*.pending'))
    assert ShopImages(tmp_path, 'run').records() == images.records()


def test_archive_gate_separates_image_only_maps_and_save_issue(tmp_path):
    from rouge.ui.player_history_store import archive_before_manual_reset, observed_state
    run = RunState(tmp_path/'run.json')
    run.shop_images.save(run.state['id'], 1, b'image', [])
    history = tmp_path/'history'
    assert not observed_state(run.state)
    assert archive_before_manual_reset(run, history) is None
    run.state['maps'] = {'floor': {}}
    assert observed_state(run.state)
    run.save_issue = '保存未完成'
    assert archive_before_manual_reset(run, history) is None
    run.save_issue = None
    assert archive_before_manual_reset(run, history).exists()
