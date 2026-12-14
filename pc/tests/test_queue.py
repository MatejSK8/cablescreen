from ipad_monitor.queue import FrameQueue


def test_drops_until_keyframe_and_stays_bounded():
    q = FrameQueue(limit=2)
    q.push(b"k1", True)
    q.push(b"p1", False)
    q.push(b"p2", False)
    q.push(b"p3", False)
    assert q.dropped == 2
    assert q.pop(0) == b"k1"
    q.push(b"p4", False)  # the chain is already broken
    q.push(b"k2", True)
    assert q.pop(0) == b"k2" and q.pop(0) is None


def test_close_wakes_reader():
    q = FrameQueue()
    q.close()
    assert q.pop() is None
