import cv2
import numpy as np
import pytest
from monitor.detector import Detector


@pytest.fixture(scope="module")
def detector():
    return Detector()


def panel_fixture(detector, model_index=0):
    """Synthetic arrangement tests structure, not real-world accuracy."""
    model = detector.models[model_index]
    image = np.full((800, 1200, 3), 50, np.uint8)
    origin = (100, 80)
    width, height = model["header_size"]
    image[80:80+height,100:100+width] = 245
    for kind in ("title", "content"):
        dx,dy,w,h = model[kind+"_rect"]
        patch = model[kind+"_image"]
        image[80+dy:80+dy+h,100+dx:100+dx+w] = cv2.cvtColor(patch,cv2.COLOR_GRAY2BGR)
    return image


@pytest.mark.parametrize("model_index", [0,1,2])
@pytest.mark.parametrize("scale", [1.,1.25,1.5])
def test_fixed_chrome_detected_at_multiple_scales(detector, model_index, scale):
    image = panel_fixture(detector, model_index)
    image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    result = detector.detect(image)
    assert result.detected
    assert result.phase == detector.models[model_index]["phase"]


def test_title_alone_is_not_sufficient(detector):
    image = panel_fixture(detector)
    image[200:] = 50
    assert not detector.detect(image).detected


def test_content_alone_is_not_sufficient(detector):
    image = panel_fixture(detector)
    image[:150] = 50
    assert not detector.detect(image).detected


@pytest.mark.parametrize("value", [0,50,220,255])
def test_blank_frame_does_not_trigger(detector, value):
    assert not detector.detect(np.full((720,1280,3), value, np.uint8)).detected


def test_mismatched_title_and_far_away_content_does_not_trigger(detector):
    image = panel_fixture(detector)
    image[200:] = np.roll(image[200:], 350, axis=1)
    assert not detector.detect(image).detected


def test_unexecuted_checks_are_distinguishable(detector):
    blank=detector.detect(np.zeros((720,1280,3),np.uint8))
    assert not blank.title_checked and not blank.content_checked
    image=panel_fixture(detector)
    image[80:110,100:600]=245
    result=detector.detect(image)
    assert result.title_checked and not result.content_checked and not result.detected
