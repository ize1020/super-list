# רשימת קניות משותפת + השוואת מחירים (סופר ספיר / רמי לוי)

אפליקציית אנדרואיד לשני טלפונים: רשימת קניות אחת, מסונכרנת בזמן אמת דרך Firebase,
עם מחיר של כל פריט בשני הסניפים שבחרתם (מקבצי שקיפות המחירים הרשמיים, מתעדכנים כל בוקר).

## מה יש כאן

| תיקייה | מה |
|---|---|
| `android/` | האפליקציה (מעטפת WebView, הממשק ב-`app/src/main/assets/www/index.html`) |
| `scripts/fetch_prices.py` | מוריד את קבצי המחירים של הסניפים שב-`branches.json` ובונה `data/prices.json` |
| `data/stores.json` | רשימת כל הסניפים של שתי הרשתות (נוצר בריצה הראשונה) |
| `data/prices.json` | המחירים של שני הסניפים הנבחרים, ממוזגים לפי ברקוד |
| `.github/workflows/build-apk.yml` | בונה APK בכל push ומפרסם אותו ב-Release בשם `latest` |
| `.github/workflows/prices.yml` | מריץ את סקריפט המחירים כל יום ב-06:00 (ואפשר ידנית) |

## הקמה חד-פעמית (10 דקות)

1. **Firebase** (חינם): https://console.firebase.google.com → Add project → בלי Analytics.
   Build → Realtime Database → Create database → אזור `europe-west1` → Start in **locked mode**.
   בלשונית **Rules** הדביקו ופרסמו:
   ```json
   {
     "rules": {
       "households": {
         "$code": {
           ".read":  "$code.length >= 20",
           ".write": "$code.length >= 20"
         }
       }
     }
   }
   ```
   העתיקו את כתובת ה-DB (`https://<project>-default-rtdb.europe-west1.firebasedatabase.app`).
2. **סניפים**: Actions → `prices` → Run workflow. הריצה כותבת `data/stores.json`. מצאו בו את הסניפים
   שלכם, כתבו את המספר התלת-ספרתי ב-`branches.json` (`store_id`), commit, והריצו שוב. עכשיו יש `data/prices.json`.
3. **APK**: Actions → `build-apk` → Run workflow. הורדה מהטלפון:
   `https://github.com/ize1020/super-list/releases/latest/download/super-list.apk`
   (אשרו לדפדפן "התקנה ממקור לא ידוע").
4. **באפליקציה** (בכל טלפון): כתובת ה-Firebase, קוד בית (הראשון יוצר, השני מקליד את אותו קוד),
   כתובת `prices.json` (`https://raw.githubusercontent.com/ize1020/super-list/main/data/prices.json`), והשם שלכם.

## שימוש

- מקלידים שם מוצר: ההשלמה האוטומטית מציעה מוצרים מקובץ המחירים עם המחיר בשתי הרשתות. בחירה מההצעות
  קושרת את הפריט לברקוד, ואז הוא נספר בסכום למעלה. הקלדה חופשית (בלי בחירה) מוסיפה פריט בלי מחיר.
- נגיעה בפריט = נקנה. ✕ מוחק. "נקה את הסל" מוחק את כל מה שסומן.
- הסכום למעלה הוא רק על הפריטים שעדיין לא נקנו ושיש להם מחיר; הרשת הזולה מודגשת.

## מגבלות ידועות

- פירות, ירקות, לחם במשקל ומעדנייה לא תמיד חולקים ברקוד בין רשתות, ולכן לא תמיד יושוו.
- המחירים הם של הסניפים שנבחרו בלבד ונכונים לבוקר האחרון; מבצעים (קבצי Promo) לא נכללים בגרסה הזו.
- אבטחת הרשימה היא קוד הבית הארוך (כמו קישור שיתוף). אל תשתפו אותו.
