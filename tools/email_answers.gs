// google apps script: receives a participant's answers from the study page,
// emails them to you as a .json attachment and keeps a copy in a drive folder
//
// setup (about 15 minutes, once):
// 1. go to script.google.com -> new project, paste this whole file in place of the code there
// 2. set EMAIL_TO below to your address (and FOLDER_ID if you want drive copies, else leave "")
// 3. deploy -> new deployment -> type: web app
//      execute as: me
//      who has access: anyone
//    -> deploy, allow the permissions google asks for (send email as you, drive)
// 4. copy the web app url (ends in /exec) and put it in CONFIG.emailUrl in study1.js
// after changing this script, deploy again (deploy -> manage deployments -> edit -> new version)

const EMAIL_TO = "you@example.com";
const FOLDER_ID = "";            // id of a drive folder (from its url), or "" for no drive copy
const MAX_BYTES = 2000000;       // ignore anything bigger than 2 MB

function doPost(e) {
  try {
    const text = e.postData.contents;
    if (text.length > MAX_BYTES) return reply({ ok: false, error: "too big" });

    const data = JSON.parse(text);
    if (data.study !== "study1") return reply({ ok: false, error: "not study1" });

    // file name from the participant id (letters, numbers, - and _ only)
    const id = String(data.participant || "unknown").replace(/[^A-Za-z0-9_-]/g, "").slice(0, 40) || "unknown";
    const name = `study1-${id}.json`;
    const task = (data.blockOrder || []).join(", ");

    const file = Utilities.newBlob(text, "application/json", name);

    MailApp.sendEmail({
      to: EMAIL_TO,
      subject: `Study 1 answers: ${id} (${task})`,
      body: `Participant ${id} finished the study.\nTask: ${task}\nStarted: ${data.startedAt}\nFinished: ${data.finishedAt}\n\nAnswers attached.`,
      attachments: [file]
    });

    if (FOLDER_ID) DriveApp.getFolderById(FOLDER_ID).createFile(file);

    return reply({ ok: true });
  } catch (err) {
    return reply({ ok: false, error: String(err) });
  }
}

function reply(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
