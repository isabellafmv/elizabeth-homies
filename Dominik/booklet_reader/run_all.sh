#!/bin/sh
# Extract all five pack booklets, then score against ground_truth/. Run inside the container.
# keep going if one booklet fails
python extract.py /data/booklets/B1_Meier_p1-2.jpg /data/booklets/B1_Meier_p3-4.jpg /data/booklets/B1_Meier_p5-6.jpg --id B1
python extract.py /data/booklets/B2_Rochat_p1-2.jpg /data/booklets/B2_Rochat_p3-4.jpg --id B2
python extract.py /data/booklets/B3_Zbinden_p1-2.jpg /data/booklets/B3_Zbinden_p3-4.jpg /data/booklets/B3_Zbinden_p5-6.jpg --id B3
python extract.py /data/booklets/B4_Furrer_p1-2.jpg /data/booklets/B4_Furrer_p3-4.jpg --id B4
python extract.py /data/booklets/B5_Morand_p1-2.jpg /data/booklets/B5_Morand_p3-4.jpg --id B5
python evaluate.py B1 B2 B3 B4 B5
