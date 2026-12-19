# خطوات التركيب (بالعربي)

الملف الإنجليزي `README.md` فيه التفاصيل كلها. ده الملخص اللي تمشي عليه بالترتيب،
ومكتوب فيه بالظبط إيه اللي تدوس عليه في GitHub.

الفكرة في سطر: ريبو **public** فيه الـworkflow بس، والكود بتاعك بيفضل في ريبو
**private**. الدقايق على الريبو الـpublic مجانية ومفتوحة، والكود محدش يشوفه.

---

## ١. اعمل الريبو الـpublic

GitHub ثم **New repository**.

- الاسم: `kairo-runner`
- Visibility: **Public**
- من غير README ومن غير .gitignore ومن غير licence

بعدين من على جهازك جوه فولدر المشروع ده:

```bash
git init
git add .
git commit -m "runner"
git branch -M main
git remote add origin https://github.com/SALAH-KHAELD/kairo-runner.git
git push -u origin main
```

ممنوع تحط كود الورشة هنا. الكود مكانه `kairo-workshop`، والريبو ده بينزّله وقت
التشغيل.

---

## ٢. اعمل توكنين (مش توكن واحد)

**توكن أ: بيقرأ الكود الـprivate**

Settings ثم **Developer settings** ثم **Personal access tokens** ثم
**Fine-grained tokens** ثم **Generate new token**.

- الاسم: `kairo-runner-checkout`
- Expiration: **90 days**
- Repository access: **Only select repositories** ثم `kairo-workshop`
- Permissions: **Contents: Read-only** وبس

ده اللي هيبقى secret اسمه `PRIVATE_REPO_PAT`.

**توكن ب: بيشغّل الـrun من الـWorker**

- الاسم: `kairo-dispatch`
- Expiration: **90 days**
- Repository access: **Only select repositories** ثم `kairo-runner` (الـpublic)
- Permissions: **Contents: Read and write**

ليه Contents مش Actions: جيت هاب بتحط `repository_dispatch` تحت صلاحية Contents،
فأي توكن بيشغّل run لازم يكون معاه write على الريبو اللي بيشغّله. وعشان كده
التوكن ده لازم يكون مربوط بالريبو الـpublic بس، اللي مفيهوش كود.

التوكن ده بيروح في الـWorker مكان `GITHUB_TOKEN`.

التوكنين بينتهوا بعد ٩٠ يوم. حطّ تذكير قبلها بأسبوع، لأن التوكن المنتهي بيبان
زي عطل في السيستم.

---

## ٣. حط الـ6 secrets

Repo ثم **Settings** ثم **Secrets and variables** ثم **Actions** ثم
**New repository secret**. الأسماء بالظبط كده:

| الاسم | القيمة |
| --- | --- |
| `PRIVATE_REPO` | `SALAH-KHAELD/kairo-workshop` |
| `PRIVATE_REPO_REF` | `main` |
| `PRIVATE_REPO_PAT` | توكن أ |
| `WORKER_BASE_URL` | `https://kairo-ai.rfael-pl.workers.dev` |
| `BROWSER_AGENT_SECRET` | نفس القيمة اللي في الـWorker |
| `SCREENSHOT_HOSTS` | نفس قيمة `SCREENSHOT_URL_HOSTS` في الـWorker |

كلهم secrets ومفيش variables، لأن الـvariable في ريبو public أي حد يقدر يقراه.

---

## ٤. احمي main

Settings ثم **Branches** ثم **Add branch protection rule**.

- Branch name pattern: `main`
- **Require a pull request before merging** (من غير approvals، انت لوحدك)
- **Do not allow bypassing the above settings**
- **Block force pushes**
- **Do not allow deletions**

ده أهم بند في الصفحة كلها: محدش يقدر يعدّل `run-job.yml` على main من غير PR
انت اللي بتعمله merge. والملف ده هو اللي شايل توكن الكود، فده اللي يستاهل الحماية.

---

## ٥. ظبط إعدادات Actions

Settings ثم **Actions** ثم **General**.

- **Fork pull request workflows from outside collaborators**: اختار
  *Disable actions*
- **Workflow permissions**: *Read repository contents and packages permissions*
- **Allow GitHub Actions to create and approve pull requests**: اقفلها

---

## ٦. عدّل الـWorker

تلات حاجات، والكود جاهز للنسخ في `docs/worker-integration.md`:

1. خزّن بيانات الدخول بدل ما تبعتها في الـpayload: تشفير AES-256-GCM بمفتاح
   `CREDS_KEY` وجدول `job_credentials` بالـjob_id. الـSQL موجود في الملف.
2. ضيف route جديد `GET /api/job-credentials` عشان الـrunner ياخد البيانات مرة
   واحدة بتوقيع وصلاحية ٣٠٠ ثانية.
3. سيب `POST /api/browser/callback` زي ما هو بالظبط. نفس الـbody ونفس التوقيع.

متغيرات جديدة في الـWorker:

| الاسم | القيمة |
| --- | --- |
| `CREDS_KEY` | `openssl rand -base64 32` |
| `GITHUB_TOKEN` | توكن ب |
| `GITHUB_REPO` | `SALAH-KHAELD/kairo-runner` |

---

## ٧. جرّب أول run

```bash
curl -sS -X POST \
  -H "Accept: application/vnd.github+json" \
  -H "Authorization: Bearer $GITHUB_TOKEN" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  https://api.github.com/repos/SALAH-KHAELD/kairo-runner/dispatches \
  -d '{"event_type":"kairo_workshop_job","client_payload":{"job_id":"job_test_001","user_id":"7269019815","task_type":"smoke-test","description":"first run","callback_url":"https://<worker>/api/browser/callback"}}'
```

بعدها افتح **Actions** ثم **run-job**. أول run بياخد حوالي ٩٠ ثانية لأن تحميل
ffmpeg وتثبيت المكتبات بيحصلوا مرة واحدة بس.

في اللوج لازم تلاقي `credentials: fetched (2 value(s), masked)`، وممنوع تشوف
الباسورد نفسه في أي سطر.

---

## ٨. التغييرين في الريبو الـprivate

1. ضيف `workshop/run.py`: خد شكل `examples/workshop/run.py`، وحط كودك جوه
   `run_steps()`. الأمر اللي الـworkflow بينفذه هو:

   ```bash
   .venv/bin/python -m workshop.run --job "$KAIRO_JOB_FILE" --out "$KAIRO_RESULT_FILE"
   ```

2. ضيف `requirements.txt` في root الريبو. الهاش بتاعه هو مفتاح الكاش، فالنسخ
   المثبتة (pinned) هي اللي بتخلي الكاش مفيد.

مفيش أي حاجة تانية. ولا `.env` ولا توكن ولا باسورد في الريبو الـprivate كمان.

---

## ٩. لو حاجة اتسربت

بالترتيب، ومتجربش تعكس الترتيب:

1. **غيّر القيمة المسربة الأول.** باسورد: غيّره على الموقع. توكن: الغيه من
   Developer settings واعمل واحد جديد. `BROWSER_AGENT_SECRET`: غيّره في الـWorker
   وفي GitHub Secrets في نفس الدقيقة.
2. **بعدين امسح الـrun.** Actions ثم الـrun ثم **...** ثم **Delete run and logs**.
   المسح تنظيف مش حل، لأن اللوج ممكن يكون اتاخد copy في ثواني.
3. شوف القيمة دي كانت بتفتح إيه تاني.
4. اكتب اللي حصل.

`SECURITY.md` فيه التفاصيل الكاملة.
