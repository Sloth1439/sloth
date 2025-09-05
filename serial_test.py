#!/usr/bin/env python3
import serial
import time

ser = serial.Serial("/dev/cu.usbserial-A10LOKFK", 115200, timeout=1)
time.sleep(0.2)
ser.reset_input_buffer()
ser.reset_output_buffer()

buf = b""
start_time = time.time()

while time.time() - start_time < 5:
    if ser.in_waiting:
        buf += ser.read(ser.in_waiting)
        if b"\n" in buf:
            line = buf.decode(errors="ignore").strip()
            print("[MAC] Received:", line)
            reply = "ack_from_mac\n"
            ser.write(reply.encode())
            print("[MAC] Sent:", reply.strip())
            break
else:
    print("[MAC] No message received")

ser.close()