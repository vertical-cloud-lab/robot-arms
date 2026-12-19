# Runs ON mpzy: for each video ID, fetch its watch page (rate-capped) and print only the
# playability status, live flags, title and length.
for v in "$@"; do
  html=$(curl -s --max-time 30 --limit-rate 400k -A "Mozilla/5.0" -H "Accept-Language: en-US" "https://www.youtube.com/watch?v=$v&hl=en")
  st=$(printf '%s' "$html" | grep -o '"playabilityStatus":{"status":"[A-Z_]*"' | head -1 | sed 's/.*"status":"//; s/"//')
  rs=$(printf '%s' "$html" | grep -o '"playabilityStatus":{[^}]*"reason":"[^"]*"' | head -1 | sed 's/.*"reason":"//; s/"$//')
  len=$(printf '%s' "$html" | grep -o '"lengthSeconds":"[0-9]*"' | head -1 | grep -o '[0-9]*')
  live=$(printf '%s' "$html" | grep -o '"isLiveContent":[a-z]*' | head -1)
  now=$(printf '%s' "$html" | grep -o '"isLiveNow":[a-z]*' | head -1)
  title=$(printf '%s' "$html" | grep -o '<title>[^<]*' | head -1 | sed 's/<title>//')
  start=$(printf '%s' "$html" | grep -o '"startTimestamp":"[^"]*"' | head -1)
  end=$(printf '%s' "$html" | grep -o '"endTimestamp":"[^"]*"' | head -1)
  echo "$v | $st | ${rs:-} | len=${len:-?} | $live $now | $start $end | $title"
done
