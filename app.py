from flask import Flask, jsonify, render_template, request
import urllib.request
import xml.etree.ElementTree as ET
import re
from datetime import datetime, timedelta
import html

app = Flask(__name__)

# Cache configuration
CACHE_DURATION = timedelta(minutes=10)
_notes_cache = {
    'data': None,
    'last_updated': None
}

FEED_URL = "https://docs.cloud.google.com/feeds/bigquery-release-notes.xml"
NAMESPACES = {'atom': 'http://www.w3.org/2005/Atom'}

def fetch_and_parse_notes():
    """Fetches and parses the BigQuery release notes Atom feed."""
    req = urllib.request.Request(
        FEED_URL, 
        headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
    )
    
    with urllib.request.urlopen(req, timeout=15) as response:
        xml_data = response.read()
        
    root = ET.fromstring(xml_data)
    entries = root.findall('atom:entry', NAMESPACES)
    
    all_notes = []
    item_id_counter = 1
    
    for entry in entries:
        date_str = entry.find('atom:title', NAMESPACES).text
        iso_date = entry.find('atom:updated', NAMESPACES).text
        
        link_elem = entry.find('atom:link', NAMESPACES)
        base_link = link_elem.attrib.get('href') if link_elem is not None else 'https://cloud.google.com/bigquery/docs/release-notes'
        
        content_elem = entry.find('atom:content', NAMESPACES)
        content_html = content_elem.text if content_elem is not None else ''
        
        # Split the HTML content by <h3> to separate multiple release notes for the same date
        segments = re.split(r'<h3>', content_html)
        
        for segment in segments:
            if not segment.strip():
                continue
                
            parts = segment.split('</h3>', 1)
            if len(parts) == 2:
                note_type = parts[0].strip()
                note_content = parts[1].strip()
            else:
                note_type = "Notice"
                note_content = segment.strip()
            
            # Clean up the note type (ensure standard capitalization)
            note_type = note_type.title()
            
            # Construct a clean anchor ID for the specific item if possible
            anchor = date_str.replace(" ", "_").replace(",", "")
            item_link = f"{base_link}#{anchor}"
            
            all_notes.append({
                "id": f"bq-note-{item_id_counter}",
                "date": date_str,
                "iso_date": iso_date,
                "type": note_type,
                "content": note_content,
                "link": item_link
            })
            item_id_counter += 1
            
    return all_notes

def get_notes(force_refresh=False):
    """Retrieves release notes, utilizing the in-memory cache if fresh."""
    global _notes_cache
    now = datetime.now()
    
    if (force_refresh or 
        _notes_cache['data'] is None or 
        _notes_cache['last_updated'] is None or 
        (now - _notes_cache['last_updated']) > CACHE_DURATION):
        
        try:
            notes = fetch_and_parse_notes()
            _notes_cache['data'] = notes
            _notes_cache['last_updated'] = now
            print(f"[{now.isoformat()}] Successfully updated release notes cache. Parsed {len(notes)} items.")
        except Exception as e:
            print(f"[{now.isoformat()}] Error updating cache: {e}")
            # Fall back to existing cache if fetching fails
            if _notes_cache['data'] is None:
                raise e
                
    return _notes_cache['data'], _notes_cache['last_updated']

@app.route('/')
def index():
    """Renders the dashboard UI."""
    return render_template('index.html')

@app.route('/api/notes')
def api_notes():
    """API endpoint to get parsed release notes."""
    try:
        force = request.args.get('refresh', 'false').lower() == 'true'
        notes, last_updated = get_notes(force_refresh=force)
        return jsonify({
            "status": "success",
            "notes": notes,
            "cached_at": last_updated.isoformat(),
            "cache_duration_seconds": CACHE_DURATION.total_seconds()
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

@app.route('/api/refresh', methods=['POST'])
def api_refresh():
    """API endpoint to force refresh the cache."""
    try:
        notes, last_updated = get_notes(force_refresh=True)
        return jsonify({
            "status": "success",
            "message": "Cache refreshed successfully",
            "notes_count": len(notes),
            "cached_at": last_updated.isoformat()
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5000, debug=True)
