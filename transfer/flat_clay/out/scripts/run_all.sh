#!/bin/bash
# Seeds and prompts = the earlier job's final picks (out/checks.json of 2026-12-06).
cd "$(dirname "$0")"
PY=../../python_embeded/python.exe
declare -A SEED=([front]=1 [front_right]=1 [left]=2 [back_right]=1 [back]=1 [back_left]=1 [right]=2 [front_left]=2 [top_front]=1 [top_back]=1 [under_front]=2 [under_back]=2)
REAR=" back_right back back_left top_back "   # under_back used prompt_a in the earlier job (design_back via paint.py)
for v in front front_right left back_right back back_left right front_left top_front top_back under_front under_back; do
  p=prompt_a.txt; [[ "$REAR" == *" $v "* ]] && p=prompt_rear.txt
  $PY -s paint.py $v ${SEED[$v]} i2i 0.8 $p out/paint_$v.png >> runs.jsonl || echo "FAIL $v" >> runs.jsonl
  $PY -s check.py $v out/paint_$v.png | sed "s/^/{\"view\":\"$v\",\"c\":/; s/\$/}/" >> check_lines.jsonl
done
echo DONE
