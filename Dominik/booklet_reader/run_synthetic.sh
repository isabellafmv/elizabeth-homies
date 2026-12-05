#!/bin/sh
# Extract the 20 synthetic booklets (GSK Data/04_additional_booklets/synthetic_vaccination_booklets_20)
# as S01-S20, then score against their JSON labels. Run inside the container.
D=/data/extra/synthetic_vaccination_booklets_20
for i in 01 02 03 04 05 06 07 08 09 10 11 12 13 14 15 16 17 18 19 20; do
  python extract.py $D/booklet_$i.png --id S$i
done
python tools/eval_synthetic.py --labels $D
