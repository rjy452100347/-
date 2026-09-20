"""Controlled visual fixture for manually checking the packaged EXE."""
import argparse
from pathlib import Path
import cv2
from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QApplication, QHBoxLayout, QPushButton, QVBoxLayout, QWidget


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("video_dir",type=Path)
    parser.add_argument("--seconds",type=int,default=300)
    args=parser.parse_args()
    images=[]
    for name,at in (("4.mp4",0),("1.mp4",0),("1.mp4",4)):
        cap=cv2.VideoCapture(str(args.video_dir/name));cap.set(cv2.CAP_PROP_POS_MSEC,at*1000)
        ok,frame=cap.read();cap.release()
        if not ok:raise RuntimeError(f"Cannot read {name}")
        images.append(QImage(frame.data,frame.shape[1],frame.shape[0],frame.strides[0],QImage.Format_BGR888).copy())
    app=QApplication([])
    class Canvas(QWidget):
        def __init__(self):
            super().__init__();self.index=0;self.tick=0;self.setMinimumSize(700,470)
        def select(self,index):self.index=index;self.update()
        def advance(self):self.tick+=1;self.update()
        def paintEvent(self,event):
            p=QPainter(self);p.drawImage(self.rect(),images[self.index])
            p.fillRect(0,0,8,8,QColor(self.tick%255,30,50))
    window=QWidget();window.setWindowTitle("LieDetectorMonitor TEST FIXTURE")
    layout=QVBoxLayout(window);row=QHBoxLayout();canvas=Canvas()
    for index,label in enumerate(("Normal scene", "Intro dialog", "Game dialog")):
        button=QPushButton(label);button.clicked.connect(lambda checked=False,i=index:canvas.select(i));row.addWidget(button)
    layout.addLayout(row);layout.addWidget(canvas);window.resize(980,720)
    timer=QTimer(window);timer.timeout.connect(canvas.advance);timer.start(50)
    window.show();QTimer.singleShot(args.seconds*1000,app.quit)
    return app.exec()


if __name__ == "__main__":raise SystemExit(main())
