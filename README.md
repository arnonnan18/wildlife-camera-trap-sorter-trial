# 🐾 Wildlife Camera Trap Sorter — Trial

แอปคัดแยกภาพและวิดีโอจากกล้องดักถ่ายสัตว์ป่า (camera trap) ทำงานในเบราว์เซอร์ ภาพทั้งหมดอยู่ในเครื่องของคุณ ไม่ถูกอัปโหลดไปไหน พร้อม AI 2 ขั้น: **MegaDetector** คัดภาพว่างออก และ **SpeciesNet** (Google) แนะนำชนิดสัตว์

*A browser app for sorting camera-trap photos and videos, fully offline, with MegaDetector (empty-frame screening) and Google SpeciesNet (species suggestions) running on your own computer.*

▶️ วิดีโอสอนใช้งาน: https://youtu.be/EL5B4S_IwPk

🌐 ลองใช้ออนไลน์ (ไม่ต้องดาวน์โหลด): https://arnonnan18.github.io/wildlife-camera-trap-sorter-trial/

> **รุ่นทดลอง (Trial):** เปิดได้สูงสุด **200 ไฟล์ต่อครั้ง** ฟีเจอร์อื่นใช้ได้ครบ
> *Trial limit: up to 200 files per session. All other features are included.*

---

## ความสามารถ / Features

- อ่านรหัสกล้องจากชื่อโฟลเดอร์ (เช่น `CM01`, `CR05`) และวันเวลาจาก EXIF ให้อัตโนมัติ
- ติดป้ายชนิดสัตว์ด้วยคีย์ลัด รองรับภาพ JPG/PNG และวิดีโอ AVI / MOV / MP4
- จัดกลุ่มภาพเป็นเหตุการณ์ (event) ตามช่วงเวลาที่ตั้งได้ (ค่าเริ่มต้น 60 วินาที)
- แก้ไขรายการชนิดสัตว์ คีย์ลัด และลำดับได้เอง
- AI ขั้นที่ 1 — MegaDetector v5a ในเบราว์เซอร์ (WebGPU / WASM)
- AI ขั้นที่ 2 — SpeciesNet บนเครื่องของคุณผ่านเซิร์ฟเวอร์ Python ภายในเครื่อง
- ส่งออก CSV (CameraID, species, วันเวลา, count, Age, Sex, Events, Path, Remarks) หรือคัดลอกภาพแยกโฟลเดอร์ตามชนิด
- บันทึกความคืบหน้าในเบราว์เซอร์อัตโนมัติ

## เริ่มใช้งาน / Quick start

### แบบที่ 1 — คัดแยกด้วยมือ (ไม่ต้องติดตั้งอะไร)

1. ดาวน์โหลด repo นี้ (ปุ่ม **Code → Download ZIP**) แล้วแตกไฟล์
2. ดับเบิลคลิก `CameraTrap_Sorter.html` เปิดด้วย Chrome หรือ Edge
3. กด **เปิดโฟลเดอร์ภาพ** แล้วเลือกโฟลเดอร์รอบสำรวจ

### แบบที่ 2 — ใช้ AI ช่วย (Windows)

ต้องมี [Python 3.12](https://www.python.org/downloads/) (ติ๊ก *Add python.exe to PATH* ตอนติดตั้ง) และอินเทอร์เน็ตตอนติดตั้งครั้งแรก (~2–3 GB)

1. ดับเบิลคลิก `install_ai.bat` — ติดตั้ง SpeciesNet และแปลงโมเดล MegaDetector (ครั้งเดียว)
2. ดับเบิลคลิก `start_ai.bat` — แอปจะเปิดที่ `http://127.0.0.1:8765` (เปิดหน้าต่างดำทิ้งไว้ระหว่างใช้งาน)
3. **ขั้นที่ 1:** กด *โหลดโมเดล* → *ตรวจภาพในรายการ* → ตรวจภาพว่างแล้วกด *ติดป้าย EMPTY*
4. **ขั้นที่ 2:** ใส่ที่อยู่โฟลเดอร์ภาพ (เช่น `E:\Survey\Round 4`) → กด *ส่งไประบุชนิด* → กด Enter เพื่อยอมรับคำแนะนำ หรือยอมรับทั้งหมดที่ความมั่นใจ ≥ 80%

หากโมเดลเสีย (เช่น ปิดหน้าต่างระหว่างดาวน์โหลด) ให้รัน `repair_ai.bat`

## คีย์ลัด / Shortcuts

| คีย์ | การทำงาน |
|---|---|
| `1`–`9` ฯลฯ | ติดป้ายชนิดสัตว์ตามรายการ |
| `0` | ภาพว่าง (Empty) |
| `←` `→` | เลื่อนภาพ |
| `G` | ใช้ชนิดเดียวกันกับทั้งเหตุการณ์ |
| `Enter` | ยอมรับคำแนะนำจาก AI |

## ความเป็นส่วนตัว / Privacy

ภาพและวิดีโอไม่ถูกส่งออกนอกเครื่อง แอปโหลดเพียงไลบรารี ONNX Runtime Web จาก CDN และ SpeciesNet ดาวน์โหลดโมเดลครั้งแรกจาก Kaggle เท่านั้น

## ข้อควรระวัง / Disclaimer

คำแนะนำจาก AI อาจผิดพลาด ควรตรวจสอบชนิดสัตว์ก่อนนำไปใช้ในงานวิจัยหรือรายงานเสมอ

## รุ่นเต็ม / Full version

ต้องการใช้งานเกิน 200 ไฟล์ต่อครั้ง หรือใช้ในโครงการ ติดต่อผู้พัฒนาผ่าน [Issues](../../issues) ของ repo นี้

## เครดิต / Credits

- พัฒนาโดย **Arnon Rokprai** © 2026 — สงวนลิขสิทธิ์ (ดู [LICENSE](LICENSE))
- [MegaDetector](https://github.com/agentmorris/MegaDetector) — Microsoft AI for Good / Dan Morris (MIT)
- [SpeciesNet](https://github.com/google/cameratrapai) — Google (Apache 2.0)
- [ONNX Runtime Web](https://onnxruntime.ai/) — Microsoft (MIT)
