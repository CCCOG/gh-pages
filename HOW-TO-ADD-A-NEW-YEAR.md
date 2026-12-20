# How to add next year's Daily Texts to the website

Do this once a year, any time after the new Daily Texts file arrives (usually in
December). It takes about 5 minutes. The website switches to the new year on
its own on January 1.

**You need:**

- The Daily Texts file that was emailed to you. It is a **.txt** file (plain text).
- The church's GitHub sign-in.

You do **not** need to open, edit, or rename the file.

---

## Step 1: Save the file to your computer

Open the email and save the attached file, for example to your Desktop.

> If the attachment is a Word document (.doc or .docx) instead of a .txt file,
> open it in Word, choose **File → Save As**, pick **Plain Text (.txt)** as the
> format, and save it. Use that .txt file in the next steps.

## Step 2: Open the website's GitHub page

Go to **https://github.com/CCCOG/gh-pages** and sign in. The **Sign in** link is
at the top right.

## Step 3: Upload the file

1. Click the **Add file** button, which is above the list of files on the
   right-hand side, then click **Upload files**.
2. Drag the file from your Desktop onto the page, or click **choose your
   files** and pick it.
3. Wait until the file's name appears under the upload box.

## Step 4: Choose "start a pull request" (important)

Further down the same page there is a box called **Commit changes**.

1. Select the **second** choice: **Create a new branch for this commit and
   start a pull request**.
2. Click the green **Propose changes** button.
3. On the next page, click the green **Create pull request** button.

## Step 5: Wait for the check (about 2 minutes)

The website now reads the file and checks every day of the year. Stay on the
page. After a minute or two a comment from **github-actions** appears near the
bottom. If nothing has appeared after 3 minutes, refresh the page.

**If the comment says ✅ Ready to publish:**

1. Scroll to the bottom of the page.
2. Click the green **Merge pull request** button.
3. Click **Confirm merge**.

That's it. Within about 10 minutes the website has the new year. You can check
by going to the church's Daily Text page and searching for a date in the new
year. You can ignore the **Delete branch** button, or click it to tidy up.

**If the comment says ❌ Not ready to publish yet:**

Nothing has been published and the website still works as before. Copy the
address of the page you are on (from the bar at the top of the browser) and
email it to your web helper. The page shows them exactly what needs fixing.

---

## Fixing a mistake

You can fix mistakes at any time, even after the year has been published, and
as many times as you need. Each fix goes through the same check, so a fix
can't break the website. Use whichever of these two ways is easier.

> Before you start a fix, finish any earlier upload that is still waiting
> (merge it, or click **Close pull request** at the bottom of its page), so
> that the two don't get mixed up.

### Way 1: Upload a corrected file

If you are sent a corrected file, or you corrected the file yourself, follow
**Steps 1 to 5** above with the new file. It replaces the earlier file for that
year, and when you merge it the website updates.

### Way 2: Fix a small typo directly on GitHub

Good for a word or two, such as a misspelling in a prayer.

1. Go to **https://github.com/CCCOG/gh-pages**, sign in, and click the
   **source** folder.
2. Click the file for the year, for example **2027.txt**.
3. Click the **pencil** icon (✏️) at the top right of the file to edit it.
4. Find the mistake. Press **Ctrl+F** (or **⌘+F** on a Mac) to search for a
   few words near it. Correct it, and change nothing else.
5. Click the green **Commit changes…** button. In the box that opens, choose
   **Create a new branch for this commit and start a pull request**, then click
   **Propose changes**.
6. Continue from **Step 4, part 3** above: click **Create pull request**, wait
   for the ✅ comment, then **Merge pull request** → **Confirm merge**.

---

## Questions

**Can I do this in December, before the new year starts?**
Yes, that is the best time. The website keeps showing today's text and moves to
the new year by itself on January 1.

**I picked "Commit directly to the master branch" by mistake. What now?**
That's OK. The file is still checked and published automatically if
everything is fine. If there is a problem, GitHub emails you, and the website
keeps working as before. Forward that email to your web helper.

**Do I need to rename the file?**
No. Any name is fine, for example "DT2027 no hymns for posting.txt".
