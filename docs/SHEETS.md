# Google Sheets tuzilmasi va kiritish qoidalari

Loyiha ma'lumotlari bitta Google Sheets faylida saqlanadi. Bot ma'lumotlarni to'g'ridan-to'g'ri xotira keshiga yuklab oladi.

## 1. Varaqlar va ustunlar

### `jadval` varag'i
Har bir qator bitta reysning bitta bekatdagi to'xtashini bildiradi.
- `reys_no` — Reys raqami (masalan: `6603`). Bo'sh qolishi mumkin emas.
- `yonalish` — Reys yo'nalishi (masalan: `Toshkent - Xojikent`).
- `tartib` — Bekatning reysdagi ketma-ketlik raqami (`1`, `2`, `3`, ...).
- `bekat` — Bekatning asosiy lotincha nomi (`bekatlar` varag'idagi `asosiy_nom` bilan bir xil bo'lishi shart).
- `kelish` — Bekatga yetib kelish vaqti (`HH:MM`). Boshlang'ich bekat uchun bo'sh qoldirilishi mumkin.
- `jonash` — Bekatdan jo'nab ketish vaqti (`HH:MM`). Oxirgi bekat uchun bo'sh qoldirilishi mumkin.
- `qatnov_kunlari` — Reys qatnaydigan kunlar.

### `bekatlar` varag'i
Foydalanuvchilar yozadigan turli xil nomlarni yagona standart nomga bog'lash uchun xizmat qiladi.
- `asosiy_nom` — Bekatning standart lotincha nomi (masalan: `Toshkent`).
- `rus_nomi` — Bekatning ruscha nomi (masalan: `Ташкент`).
- `aliaslar` — Vergul bilan ajratilgan barcha variantlar: kirillcha, qisqartmalar va ko'p uchraydigan xato yozilishlar (masalan: `тошкент, tashkent, toshken, tshk`).

### `ozgarishlar` varag'i
Bekor qilingan yoki vaqti o'zgargan reyslar ro'yxati (qo'lda yoki kanal tahlili orqali to'ldiriladi).
- `id` — Noyob tartib raqami.
- `sana` — O'zgarish amal qiladigan sana (`YYYY-MM-DD`).
- `reys_no` — O'zgargan reys raqami.
- `tur` — O'zgarish turi: `bekor`, `kechikish`, `yangi_vaqt`, `tiklandi`.
- `yangi_vaqt` — Agar kechikish yoki vaqt o'zgarishi bo'lsa, yangi jo'nash vaqti (`HH:MM`).
- `izoh` — Qo'shimcha ma'lumot.
- `manba` — `qolda` yoki `kanal`.
- `kanal_xabar_id` — Agar kanaldan olingan bo'lsa, xabar ID raqami (qo'lda kiritilganda bo'sh qoladi).
- `holat` — `yangi` (guruhga yuborilishi kerak), `yuborildi`, `yuborilmaydi`.
- `yaratilgan` — Qator qo'shilgan vaqt.

---

## 2. Kiritish qoidalari

1. **Vaqt formati:** Har doim 24 soatlik `HH:MM` ko'rinishida yoziladi (masalan: `08:30`, `8:30` emas).
2. **Qatnov kunlari (`qatnov_kunlari`):** Faqat quyidagi qiymatlardan biri ishlatiladi:
   - `har kuni`
   - `ish kunlari`
   - `dam olish kunlari`
   - yoki kun raqamlari vergul bilan: `1,2,3,4,5` (`1` = dushanba, `7` = yakshanba).
3. **Alifbo mosligi:** `jadval` varag'idagi `bekat` ustunida yozilgan har bir nom `bekatlar` varag'idagi `asosiy_nom` ustunida mavjud bo'lishi shart.