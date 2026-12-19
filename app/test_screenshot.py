"""Test genkendelsen på et gemt screenshot: python test_screenshot.py billede.png [ud.png]"""
import sys, time, cv2
import recognizer as R
rec = R.Recognizer()
img = cv2.imread(sys.argv[1])
if img.shape[1] > img.shape[0] * 2:      # to skærme side om side: brug venstre
    img = img[:, : img.shape[1] // 2]
t = time.time()
res = R.analyze(rec, img)
print("tid", round(time.time() - t, 2), "s")
for r in res:
    print(r["status"].upper(), r["item"]["name"] if r["item"] else "-", r["tile"])
if len(sys.argv) > 2:
    cv2.imwrite(sys.argv[2], R.annotate(img, res))
