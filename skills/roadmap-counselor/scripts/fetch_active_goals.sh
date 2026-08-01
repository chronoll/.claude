#!/bin/bash
# RoadMap DBから「今日が日付範囲内にあるエントリ」を全件取得し、
# タグ×選択（時間軸）の階層構造でJSON出力する。
#
# 必須環境変数: NOTION_API_KEY
# 引数: [target_date] (省略時は今日)
#
# 出力: JSON (stdout)
# {
#   "target_date": "2026-03-28",
#   "total_in_db": 115,
#   "matching": 25,
#   "by_tag": { "仕事・スキル": [...], ... }
# }

set -euo pipefail

TARGET_DATE="${1:-$(date +%Y-%m-%d)}"
DB_ID="2e6fe3f55f9a80bd9da8db7f55e86b30"

if [ -z "${NOTION_API_KEY:-}" ]; then
  echo '{"error": "NOTION_API_KEY environment variable is not set"}' >&2
  exit 1
fi

# Fetch all pages with pagination, then filter locally
ALL_PAGES=""
HAS_MORE="true"
START_CURSOR=""

while [ "$HAS_MORE" = "true" ]; do
  if [ -z "$START_CURSOR" ]; then
    BODY='{"page_size": 100}'
  else
    BODY="{\"page_size\": 100, \"start_cursor\": \"$START_CURSOR\"}"
  fi

  RESPONSE=$(curl -s -X POST "https://api.notion.com/v1/databases/$DB_ID/query" \
    -H "Authorization: Bearer $NOTION_API_KEY" \
    -H "Notion-Version: 2022-06-28" \
    -H "Content-Type: application/json" \
    -d "$BODY")

  if [ -z "$ALL_PAGES" ]; then
    ALL_PAGES="$RESPONSE"
  else
    # Merge results arrays
    ALL_PAGES=$(python3 -c "
import json, sys
existing = json.loads(sys.argv[1])
new_page = json.loads(sys.argv[2])
existing['results'].extend(new_page['results'])
existing['has_more'] = new_page.get('has_more', False)
existing['next_cursor'] = new_page.get('next_cursor')
print(json.dumps(existing))
" "$ALL_PAGES" "$RESPONSE")
  fi

  HAS_MORE=$(echo "$RESPONSE" | python3 -c "import sys,json; print(str(json.load(sys.stdin).get('has_more', False)).lower())")
  START_CURSOR=$(echo "$RESPONSE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('next_cursor', '') or '')")
done

# Filter and structure
python3 -c "
import json, sys
from collections import defaultdict

data = json.loads(sys.argv[1])
target = sys.argv[2]
results = data.get('results', [])

ORDER = ['ゴール','5年後','3年後','1年後','半年後','次回評価','3ヶ月後','今月','今週','今日']

matching = []
for r in results:
    date_prop = r['properties'].get('日付', {}).get('date')
    if not date_prop:
        continue
    start = date_prop.get('start', '')
    end = date_prop.get('end', '')

    in_range = False
    if end:
        in_range = start <= target <= end
    elif start == target:
        in_range = True

    if not in_range:
        continue

    select_prop = r['properties'].get('選択', {}).get('select')
    tags = [t['name'] for t in r['properties'].get('タグ', {}).get('multi_select', [])]
    title_arr = r['properties'].get('名前', {}).get('title', [])
    title = title_arr[0].get('plain_text', '') if title_arr else ''

    entry = {
        'id': r['id'],
        'title': title,
        'start': start,
        'end': end or start,
        'select': select_prop['name'] if select_prop else '',
        'tags': tags,
        'done': r['properties'].get('済', {}).get('checkbox', False),
        'score': r['properties'].get('自己評価', {}).get('number'),
        'relations': [rel['id'] for rel in r['properties'].get('RoadMapとのリレーション', {}).get('relation', [])],
        'url': r['url']
    }
    matching.append(entry)

# Group by tag
by_tag = defaultdict(list)
for m in matching:
    for tag in m['tags']:
        by_tag[tag].append(m)
    if not m['tags']:
        by_tag['(タグなし)'].append(m)

# Sort each tag group by time hierarchy
for tag in by_tag:
    by_tag[tag].sort(key=lambda x: ORDER.index(x['select']) if x['select'] in ORDER else -1)

output = {
    'target_date': target,
    'total_in_db': len(results),
    'matching': len(matching),
    'by_tag': dict(by_tag)
}
print(json.dumps(output, ensure_ascii=False, indent=2))
" "$ALL_PAGES" "$TARGET_DATE"
