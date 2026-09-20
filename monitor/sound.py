import winsound
from .paths import asset_dir


class SoundPlayer:
    def __init__(self):
        self.ringing = False
        self.path = str(asset_dir() / "alarm.wav")

    def set_alarm(self, ringing):
        if ringing == self.ringing:
            return
        if ringing:
            winsound.PlaySound(self.path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP | winsound.SND_NODEFAULT)
        else:
            winsound.PlaySound(None, 0)
        self.ringing = ringing

    def test(self):
        if not self.ringing:
            winsound.PlaySound(self.path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)

    def stop(self):
        winsound.PlaySound(None, 0)
        self.ringing = False
