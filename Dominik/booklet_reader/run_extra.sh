#!/bin/sh
# Extract the extra photos (X1-X7, GSK Data/04_additional_booklets), then score. Run inside the container.
python extract.py /data/extra/Impass_ausgefuellt_0.jpg --id X1
python extract.py /data/extra/images.jpeg --id X2
python extract.py /data/extra/images-2.jpeg --id X3
python extract.py /data/extra/images-3.jpeg --id X4
python extract.py /data/extra/images-4.jpeg --id X5
python extract.py /data/extra/imago0113679918h.jpeg --id X6
python extract.py /data/extra/immu_test.pdf --id X7
python evaluate.py X1 X2 X3 X4 X5 X6 X7
