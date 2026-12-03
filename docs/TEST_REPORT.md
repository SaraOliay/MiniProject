<div dir="rtl">

# گزارش اجرای تست — سامانه تحلیل تخلفات رانندگی

**مینی‌پروژه جامع بوت‌کمپ مهندسی داده** — آذر ۱۴۰۵ (December 2026)

- نفر اول: فاطمه البرزی — تست‌های خواندن، اعتبارسنجی، پاک‌سازی و تحلیل
- نفر دوم: سارا اولیائی — تست‌های پایگاه داده، بارگذاری، SQL و Docker

مخزن کد: <https://github.com/SaraOliay/MiniProject>


## ۱. خلاصه نتایج

| محیط اجرا | تعداد کل | موفق | ناموفق | رد شده (skip) | زمان |
|---|---|---|---|---|---|
| Linux بدون پایگاه داده | 60 | 58 | 0 | 2 | 0.64 ثانیه |
| Linux با PostgreSQL محلی | 60 | 60 | 0 | 0 | 0.56 ثانیه |
| macOS بدون پایگاه داده | 60 | 58 | 0 | 2 | — |
| macOS با پایگاه داده Docker (اجرای قبلی) | 60 | 60 | 0 | 0 | — |

هیچ تستی شکست نخورد. دو تست Integration فقط زمانی اجرا می‌شوند که متغیرهای اتصال به دیتابیس تنظیم شده باشند؛ در غیر این صورت به‌صورت عمدی Skip می‌شوند (بخش ۵).

## ۲. محیط اجرا

| مورد | نسخه / مقدار |
|---|---|
| سیستم‌عامل | Linux (کرنل 6.12) و macOS با Docker |
| Python | 3.13.5 (در Linux)؛ تصویر Docker برنامه: ‎`python:3.12-slim`‎ |
| pandas / numpy | 2.2.3 / 2.1.3 |
| pytest / pluggy | 8.3.4 / 1.7.0 |
| psycopg2-binary | 2.9.10 |
| PostgreSQL | 17.12 محلی در Linux؛ ‎`postgres:16`‎ در Docker Compose |
| تنظیمات pytest | ‎`pytest.ini`‎ با ‎`pythonpath = .`‎ و ‎`testpaths = tests`‎ |

## ۳. روش اجرای تست‌ها

تست‌های واحد (بدون نیاز به دیتابیس):

<div dir="ltr">

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt -r requirements-dev.txt
./venv/bin/python -m pytest -v
```

</div>

برای اجرای تست‌های Integration، ابتدا سرویس‌ها با Docker Compose بالا می‌آیند و سپس متغیرهای اتصال از سمت میزبان تنظیم می‌شوند (پورت منتشرشده):

<div dir="ltr">

```bash
docker compose up --build -d
DB_HOST=localhost DB_PORT=5432 DB_NAME=traffic_violations \
  DB_USER=pipeline DB_PASSWORD=... \
  ./venv/bin/python -m pytest -v
```

</div>

گزارش JUnit هم با ‎`--junitxml=reports/pytest-junit.xml`‎ قابل تولید است (پوشه ‎`reports/`‎ در Git ثبت نمی‌شود). توجه: تست‌های Integration جداول را با ‎`TRUNCATE`‎ خالی می‌کنند، پس باید روی دیتابیس آزمایشی اجرا شوند و بعد از آن Pipeline دوباره اجرا شود.

## ۴. فایل‌های تست و پوشش آن‌ها

| فایل تست | نفر | تعداد | آنچه پوشش می‌دهد | نتیجه |
|---|---|---|---|---|
| ‎`test_extract.py`‎ | اول | 7 | گزارش ابعاد و Null، فایل خالی (فقط Header و صفر بایت)، فایل ناموجود، ستون مفقود (با و بدون ردیف)، نادیده گرفتن ستون اضافه | 7 موفق |
| ‎`test_validate.py`‎ | اول | 10 | یک تست برای هر قانون: شناسه تکراری، تاریخ نامعتبر در برابر خالی، جریمه منفی/غیرعددی/خالی، مختصات خارج از محدوده، فیلد اجباری خالی، Boolean نامعتبر، ترتیب ثابت دلایل چندگانه، شمارش دلایل | 10 موفق |
| ‎`test_clean.py`‎ | اول | 7 | یکسان‌سازی حروف فارسی، واژگان Boolean، تبدیل تاریخ و مبلغ، پر نکردن مقادیر گمشده، قالب مختصات، جلوگیری از عبور جریمه منفی، فایل تمیز خالی | 7 موفق |
| ‎`test_analysis.py`‎ | اول | 7 | آمار جریمه و Boolean Mask آستانه، شکستن تساوی با نام، رتبه‌بندی مناطق، میانگین و روند ماهانه و سهم وسیله، متخلفان تکراری و ده درصد بالا، حالت بدون داده | 7 موفق |
| ‎`test_config.py`‎ | اول | 3 | اولویت CLI بر متغیر محیطی، مقادیر پیش‌فرض، رد quantile و محدوده نامعتبر | 3 موفق |
| ‎`test_pipeline.py`‎ | اول | 6 | End-to-end روی نمونه کثیف و فایل واقعی (فقط ردیف‌های معیوب شناخته‌شده رد می‌شوند)، قطعی بودن خروجی، عدم جایگزینی خروجی در صورت شکست، تطابق نمونه تمیز با قرارداد | 6 موفق |
| ‎`test_db_config.py`‎ | دوم | 7 | خواندن متغیرهای محیطی، مخفی ماندن رمز در repr، گزارش نام متغیر گمشده، پورت و تعداد تلاش نامعتبر | 7 موفق |
| ‎`test_connection.py`‎ | دوم | 4 | Retry خطای موقت و سپس اتصال، توقف پس از سقف تلاش (قطع اتصال)، عدم Retry برای خطای احراز هویت و خطای غیرعملیاتی | 4 موفق |
| ‎`test_csv_and_sql.py`‎ | دوم | 5 | تطابق نمونه تمیز با قرارداد، Fingerprint ردشده‌ها بدون rejected_at، رد شناسه تکراری داخل فایل، وجود 11 Query نام‌دار و 3 جدول در Schema | 5 موفق |
| ‎`test_load_cli.py`‎ | دوم | 2 | مسیر ورودی یا فایل ردشده ناموجود: خروج با کد 2 بدون اتصال به دیتابیس | 2 موفق |
| ‎`test_load_integration.py`‎ | دوم | 1 | Integration: بارگذاری نمونه در PostgreSQL، اجرای دوم بدون درج جدید، NULL ماندن district در TV000013 و latitude در TV000212، ثبت دو اجرای success در pipeline_runs | بدون DB: رد شده؛ با DB: موفق |
| ‎`test_sql_pandas_crosscheck.py`‎ | دوم | 1 | مقایسه تعداد کل، تعداد و میانگین جریمه به تفکیک نوع بین SQL و Pandas روی یک داده | بدون DB: رد شده؛ با DB: موفق |
| **جمع** |  | **60** |  | **بدون DB: 58 موفق و 2 رد شده؛ با DB: 60 موفق** |

### پوشش موارد مرزی خواسته‌شده در صورت پروژه

| مورد مرزی | تست |
|---|---|
| فایل خالی | ‎`test_empty_file_with_header_fails`‎، ‎`test_zero_byte_file_fails`‎ |
| ستون مفقود | ‎`test_missing_column_fails_even_without_rows`‎، ‎`test_missing_column_with_rows_fails`‎ |
| تاریخ نامعتبر | ‎`test_invalid_date_and_blank_date_are_different`‎ |
| مبلغ منفی | ‎`test_negative_fine_and_non_numeric_fine_and_blank_fine`‎، ‎`test_negative_fine_that_bypasses_validation_raises`‎ |
| شناسه تکراری | ‎`test_duplicate_ids_marks_every_copy`‎، ‎`test_in_file_duplicate_id_is_rejected`‎ |
| قطع اتصال دیتابیس | ‎`test_transient_failure_retries_then_connects`‎، ‎`test_connection_failure_stops_after_the_attempt_limit`‎ |
| مسیر خواندن فایل تا ثبت در دیتابیس | ‎`test_sample_load_is_idempotent`‎ (Integration) |
| مقایسه SQL و Pandas | ‎`test_sql_matches_pandas_on_sample`‎ (Integration) |

## ۵. تست‌های Skip شده و دلیل آن

| تست | دلیل Skip |
|---|---|
| ‎`test_load_integration.py::test_sample_load_is_idempotent`‎ | DB_HOST, DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD are not set |
| ‎`test_sql_pandas_crosscheck.py::test_sql_matches_pandas_on_sample`‎ | DB_HOST, DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD are not set |

این دو تست به یک PostgreSQL واقعی نیاز دارند و با ‎`pytest.mark.skipif`‎ فقط در صورت تنظیم بودن هر پنج متغیر اتصال اجرا می‌شوند. این کار باعث می‌شود تست‌های واحد بدون Docker هم قابل اجرا باشند. وقتی متغیرها به یک دیتابیس در دسترس اشاره کنند، هر دو تست اجرا شده و موفق بودند (60 از 60).

## ۶. نتایج Integration و Docker

### بارگذاری و Idempotency

| اجرا | ورودی | خوانده‌شده | معتبر | ردشده | درج‌شده | از قبل موجود | وضعیت |
|---|---|---|---|---|---|---|---|
| 1 | ‎`sample_clean.csv`‎ | 20 | 20 | 0 | 20 | 0 | success |
| 2 | ‎`clean_violations.csv`‎ + ردشده‌ها | 1190 | 1190 | 10 | 1170 | 20 | success |
| 3 | اجرای مجدد اجرای ۲ | 1190 | 1190 | 10 | 0 | 1190 | success |

- اجرای ۱ و ۲ با ‎`docker compose up --build`‎ روی macOS در ۱۲ آذر ۱۴۰۵ انجام شد؛ پس از آن جدول ‎`violations`‎ دارای 1190 و ‎`rejected_records`‎ دارای 10 ردیف بود و هر دو اجرا در ‎`pipeline_runs`‎ با وضعیت success ثبت شدند.
- همین سناریو (به‌علاوه اجرای سوم) روی PostgreSQL 17 محلی در Linux تکرار شد و دقیقاً همین اعداد را داد. اجرای سوم 0 ردیف درج کرد و 0 ردیف ردشده جدید اضافه شد؛ یعنی Load کاملاً Idempotent است.
- هر 11 Query تحلیلی اجرا و خروجی آن‌ها در ‎`data/processed/sql_results/`‎ نوشته شد. تعداد ردیف خروجی هر Query: ‎`Q1=1, Q2=1, Q3=1, Q4=8, Q5=23, Q6=7, Q7=6, Q8=75, Q9=2, Q10=126, Q11=8`‎.

### خروجی بخش Pandas

اجرای ‎`python -m src.main`‎ روی ‎`data/raw/traffic_violations.csv`‎ نتیجه زیر را داد که با تست ‎`test_real_file_rejects_only_the_known_bad_rows`‎ هم کنترل می‌شود:

<div dir="ltr">

```bash
rows_read=1200
rows_valid=1190
rows_rejected=10
reject_reason duplicate_violation_id=2
reject_reason invalid_coordinates=2
reject_reason invalid_date=1
reject_reason missing_required_field:fine_amount=1
reject_reason missing_required_field:is_repeat_offender=1
reject_reason missing_required_field:vehicle_type=1
reject_reason missing_required_field:violation_type=1
reject_reason negative_fine=1
```

</div>

## ۷. مقایسه SQL و Pandas روی کل داده

علاوه بر تست خودکار روی نمونه 20 ردیفی، خروجی‌های SQL و Pandas روی کل فایل تمیز (1190 ردیف) مقایسه شدند:

| پرسش | مقدار مقایسه‌شده | SQL | Pandas | نتیجه |
|---|---|---|---|---|
| Q1 | تعداد کل | 1190 | 1190 | یکسان |
| Q2 | پرتکرارترین نوع | سرعت غیرمجاز، 303 | سرعت غیرمجاز، 303 | یکسان |
| Q4 | میانگین جریمه 8 نوع | مثلاً چراغ قرمز 1,999,193.55 | همان | یکسان |
| Q5 | روند 23 ماه (تعداد، میانگین، مجموع) | 23 ردیف | 23 ردیف | یکسان |
| Q6 | سهم 7 نوع وسیله | سواری 0.553782 | سواری 0.553782 | یکسان |
| Q9 | میانگین دو گروه | 1,157,794.12 / 1,181,129.41 | همان | یکسان |
| Q10 | آستانه و تعداد | 1,780,000 / 126 | 1,780,000 / 126 | یکسان (همان 126 شناسه) |
| Q11 | تعداد هر دلیل رد | 8 دلیل، جمع 10 | همان | یکسان |

پرسش‌های ۳، ۷ و ۸ عمداً در مقایسه نیستند: Pandas بر اساس نام منطقه به‌تنهایی گروه‌بندی می‌کند (مثلاً «منطقه 6» = 93 با جمع چند شهر) ولی SQL بر اساس (شهر، منطقه) که تعریف درست است. پاسخ رسمی این سه پرسش خروجی SQL است.

## ۸. محدودیت‌های تست

- تست Integration روی نمونه 20 ردیفی اجرا می‌شود؛ بارگذاری کل داده و اجرای مجدد آن به‌صورت دستی (جدول بخش ۶) بررسی شد.
- برای سناریوی قطع اتصال از اتصال ساختگی (Fake) استفاده شده و دیتابیس واقعی در وسط اجرا قطع نشده است.
- زمان اجرای تست‌ها روی macOS ثبت نشده و فقط تعداد نتایج آن گزارش شده است.
- در 15 منطقه از 75 منطقه، پرتکرارترین تخلف تساوی دارد و نتیجه به Collation دیتابیس وابسته است؛ برای این حالت تست جداگانه‌ای روی Collationهای مختلف نداریم.

</div>
