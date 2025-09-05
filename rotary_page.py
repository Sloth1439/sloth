from flask import Blueprint, render_template, jsonify
import threading
from flask import current_app
import serial
import json
import time

bp = Blueprint('rotary', __name__, template_folder='templates')
ser = None
latest_selection = 0

def serial_listener():
    global latest_selection
    while True:
        try:
            line = ser.readline().decode(errors='ignore').strip()
            if not line:
                continue
            msg = json.loads(line)
            if msg.get("event") == "selection_changed":
                latest_selection = msg["value"]
                print(f"[MAC] Selection updated via serial: {latest_selection}")
            elif msg.get("event") == "button_pressed":
                print(f"[MAC] Button pressed: {msg['selection']}")
        except Exception as e:
            print()

def start_serial_listener():
    global ser
    try:
        ser = serial.Serial('/dev/tty.usbserial-A10LOKFK', 115200, timeout=1)
        time.sleep(2)
        threading.Thread(target=serial_listener, daemon=True).start()
        print("[MAC] Serial listener started")
    except Exception as e:
        print(f"[MAC] Failed to start serial listener: {e}")

@bp.route('/rotary')
def rotary():
    return render_template('rotary.html', webpages=['render', 'oscope'], selection=latest_selection)

@bp.route('/rotary/selection')
def rotary_selection():
    return jsonify(selection=latest_selection)
