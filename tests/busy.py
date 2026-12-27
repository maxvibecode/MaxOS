#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""busy.py SECONDS: how much a program gets done that wants all processors, and how evenly a
program runs that draws a picture every 16.7 ms like a game. Prints both as JSON."""
import json
import multiprocessing
import sys
import time


def work(seconds, done):
    count, end = 0, time.perf_counter() + seconds
    while time.perf_counter() < end:
        sum(i * i for i in range(20000))
        count += 1
    done.put(count)


def frames(seconds, done):
    late, end, following = [], time.perf_counter() + seconds, time.perf_counter()
    while time.perf_counter() < end:
        following += 1 / 60
        sum(i * i for i in range(60000))  # about 3 ms of work for one picture
        time.sleep(max(0, following - time.perf_counter()))
        late.append(max(0, time.perf_counter() - following) * 1000)
    late.sort()
    done.put((round(late[-1], 1), round(late[int(len(late) * 0.99)], 1)))


seconds = float(sys.argv[1]) / 2
queue = multiprocessing.Queue()
one = multiprocessing.Process(target=frames, args=(seconds, queue))
one.start()
worst, usual = queue.get()
one.join()
all_ = [multiprocessing.Process(target=work, args=(seconds, queue)) for _ in range(multiprocessing.cpu_count())]
for p in all_:
    p.start()
total = sum(queue.get() for _ in all_)
for p in all_:
    p.join()
print(json.dumps({"work": total, "worst": worst, "late 1 %": usual}))
