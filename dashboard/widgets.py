#
# Tiles of other solutions (README.md, "Kacheln anderer Lösungen"). The data
# comes from plugins this app does not know: only known fields with the right
# type get to the browser, everything else is left out.
#
import datetime
import re

TYPES=['list']
STATES=['ok', 'warn', 'alarm']
MAX_WIDGETS=20
MAX_ITEMS=50
MAX_TEXT=200


# Result of the action iot_dashboard_get_widgets => sorted list of valid tiles
def read_widgets(output):
    widgets=output.get('widgets') if isinstance(output, dict) else None
    if not isinstance(widgets, list):
        return []

    result=[]
    for widget in widgets:
        if not isinstance(widget, dict) or widget.get('type', 'list') not in TYPES:
            continue
        title=text(widget.get('title'))
        if title==None:
            continue
        items=widget.get('items')
        items=[read_item(item) for item in items[:MAX_ITEMS]] if isinstance(items, list) else []
        sorting=widget.get('sorting')
        result.append({"type": "list", "title": title, "summary": text(widget.get('summary')),
            "sorting": sorting if isinstance(sorting, int) else 100,
            "items": [item for item in items if item!=None]})

    result.sort(key=lambda widget: (widget['sorting'], widget['title']))
    return result[:MAX_WIDGETS]

def read_item(item):
    if not isinstance(item, dict) or text(item.get('text'))==None:
        return None
    color=item.get('color')
    state=item.get('state')
    return {"text": text(item['text']), "note": text(item.get('note')), "value": text(item.get('value')),
        "date": date(item.get('date')), "state": state if state in STATES else None,
        "color": color if isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", color) else None}

def text(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    return str(value).strip()[:MAX_TEXT] or None

def date(value):
    try:
        return datetime.date.fromisoformat(value[:10]).isoformat()
    except (TypeError, ValueError):
        return None
