import numpy as np
from monitor.core import AlarmState, Detection, FramePacket, LatestSlot

YES = Detection(True, "intro")
NO = Detection()


def feed(state, at, hit=True, seq=None):
    return state.observe(YES if hit else NO, FramePacket(None, at, seq if seq is not None else round(at*1000)), at)


def trigger(state):
    assert not feed(state, 0.)
    assert feed(state, .1)
    assert state.ringing and state.events == 1


def test_two_distinct_frames_required_and_duplicate_does_not_count():
    state = AlarmState()
    feed(state, 0., seq=1)
    assert not state.observe(YES, FramePacket(None, 0., 1), .1)
    assert state.events == 0
    assert feed(state, .2, seq=2)


def test_single_frame_flash_is_not_an_alarm():
    state = AlarmState()
    feed(state, 0.)
    feed(state, .1, False)
    feed(state, .2)
    assert not state.ringing


def test_phase_change_and_short_miss_are_same_episode():
    state = AlarmState(); trigger(state)
    state.acknowledge()
    feed(state, .2, False)
    state.observe(Detection(True, "game"), FramePacket(None, .3, 300), .3)
    for at in (.4,.5,.6): feed(state, at)
    assert state.events == 1 and state.muted and not state.ringing


def test_continuous_absence_rearms_and_new_event_rings():
    state = AlarmState(); trigger(state); state.acknowledge()
    for at in (.2,.4,.6,.8,1.,1.3): feed(state, at, False)
    assert not state.episode
    feed(state, 1.4); feed(state, 1.5)
    assert state.events == 2 and state.ringing and not state.muted


def test_disappearance_does_not_stop_latched_sound():
    state = AlarmState(); trigger(state)
    for at in (.2,.4,.6,.8,1.,1.3): feed(state, at, False)
    assert not state.episode and state.ringing
    state.acknowledge()
    assert not state.ringing


def test_unavailable_and_gap_do_not_mean_disappearance():
    state = AlarmState(); trigger(state); state.acknowledge()
    feed(state, .2, False)
    state.unavailable()
    feed(state, 30., False)
    feed(state, 30.1)
    assert state.episode and state.muted and state.events == 1


def test_stale_frame_does_not_trigger_or_clear():
    state = AlarmState()
    state.observe(YES, FramePacket(None, 0., 1), 1.)
    assert state.hits == 0
    trigger(state)
    state.observe(NO, FramePacket(None, 1., 1000), 2.)
    assert state.episode and state.absent_since is None


def test_long_gap_does_not_complete_confirmation():
    state = AlarmState()
    feed(state, 0.)
    feed(state, 1.)
    assert not state.ringing
    feed(state, 1.1)
    assert state.ringing


def test_out_of_order_frame_is_ignored():
    state = AlarmState()
    feed(state, 1., seq=10)
    assert not feed(state, 1.1, seq=9)
    assert not state.ringing


def test_preview_mailbox_never_replays_backlog():
    slot = LatestSlot()
    for i in range(1000): slot.publish(i)
    assert slot.dropped == 999
    assert slot.take() == 999
    assert slot.take() is None
