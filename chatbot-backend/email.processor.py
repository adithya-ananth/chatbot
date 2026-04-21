import os
import sys
import imaplib
import email
from email.header import decode_header
from dotenv import load_dotenv
from pathlib import Path
import logging

sys.path.append(str(Path(__file__).parent))  # Add parent directory to sys.path
from src.core.database import DatabaseQdrant

# Setup Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
load_dotenv()

class InstituteEmailPipeline:
    def __init__(self):
        self.username = os.getenv("GMAIL_USERNAME")
        self.password = os.getenv("GMAIL_PASSWORD")
        self.vector_db = DatabaseQdrant() 
        self.email_dir = "emails" 
        if not os.path.exists(self.email_dir):
            os.makedirs(self.email_dir)

    def _connect(self):
        imap = imaplib.IMAP4_SSL("imap.gmail.com")
        imap.login(self.username, self.password)
        return imap

    def fetch_and_ingest(self, count=5):
        # --- Configuration ---
        whitelist_senders = [
            "dean_sa@iittp.ac.in", "sa_office@iittp.ac.in", "hostel_sec@iittp.ac.in",
            "mess_sec@iittp.ac.in", "cultural_sec@iittp.ac.in", "sports@iittp.ac.in",
            "technical_sec@iittp.ac.in", "sigma.squad@iittp.ac.in", "codeclub@iittp.ac.in",
            "techmaniacs@iittp.ac.in", "gdgc_club@iittp.ac.in", "automobileclub@iittp.ac.in",
            "rocketryclub@iittp.ac.in"
        ]
        
        blocklist_keywords = [
            "LinkedIn", "Kaggle", "Security Alert", "Unstop", "Newsletter",
            "Rajbhasha", "Do not reply", "noreply", "no-reply", "notification", 
            "alerts", "spam"
        ]

        try:
            imap = self._connect()
            imap.select("INBOX")
            
            # Fetch 'ALL' instead of 'UNSEEN' to ensure we find target history
            status, messages = imap.search(None, 'ALL') 
            email_ids = messages[0].split()
            
            if not email_ids:
                logging.info("No emails found.")
                return

            for e_id in email_ids[-count:]:
                res, msg_data = imap.fetch(e_id, "(BODY.PEEK[])")  # Use PEEK to avoid marking as read
                for response in msg_data:
                    if isinstance(response, tuple):
                        msg = email.message_from_bytes(response[1])
                        
                        # 1. Extract Metadata
                        subject_raw = decode_header(msg["Subject"])[0][0]
                        subject = subject_raw.decode() if isinstance(subject_raw, bytes) else subject_raw
                        sender = msg.get("From") or ""

                        # 2. Filtering Logic
                        if any(word.lower() in subject.lower() for word in blocklist_keywords):
                            logging.info(f"🚫 SKIPPED (Blocklist): {subject}")
                            continue
                        if whitelist_senders and not any(addr.lower() in sender.lower() for addr in whitelist_senders):
                            logging.info(f"⏭️ SKIPPED (Not Whitelisted): {sender}")
                            continue

                        # 3. Process Parts (Body AND Attachments)
                        body = ""
                        if msg.is_multipart():
                            for part in msg.walk():
                                content_type = part.get_content_type()
                                content_disposition = str(part.get("Content-Disposition"))

                                # --- Extract Text Body ---
                                if content_type == "text/plain" and "attachment" not in content_disposition:
                                    try:
                                        body = part.get_payload(decode=True).decode(errors='ignore')
                                    except:
                                        pass

                                # --- Extract Attachments (Keeping Original File Extensions) ---
                                elif "attachment" in content_disposition:
                                    filename = part.get_filename()
                                    if filename:
                                        decoded_file = decode_header(filename)[0][0]
                                        if isinstance(decoded_file, bytes):
                                            decoded_file = decoded_file.decode()
                                        
                                        # Clean filename but keep original extension (e.g., .png stays .png)
                                        ext = Path(decoded_file).suffix
                                        name_only = Path(decoded_file).stem
                                        clean_name = "".join(c if c.isalnum() else "_" for c in name_only)
                                        full_filename = f"{clean_name}{ext}"
                                        
                                        attach_path = os.path.join(self.email_dir, full_filename)
                                        with open(attach_path, "wb") as f:
                                            f.write(part.get_payload(decode=True))
                                        logging.info(f"📎 ATTACHMENT SAVED: {full_filename}")
                        else:
                            payload = msg.get_payload(decode=True)
                            body = payload.decode(errors='ignore') if payload else ""

                        # 4. Save the Email Text as a .txt file
                        # (LlamaParse handles .txt perfectly, and it won't break Adobe Acrobat)
                        clean_subject = "".join(c if c.isalnum() else "_" for c in subject)[:30]
                        body_file_path = os.path.join(self.email_dir, f"BODY_{clean_subject}.txt") 
                        
                        with open(body_file_path, "w", encoding="utf-8") as f:
                            f.write(f"SENDER: {sender}\nSUBJECT: {subject}\nCONTENT: {body}")
                        
                        logging.info(f"✅ EMAIL PROCESSED: {subject}")

            # 5. Update Database
            logging.info("Indexing all files from 'emails' folder into Qdrant...")
            self.vector_db.process_pdf_directory(directory_path=self.email_dir, reset=False)
            
            imap.logout()
            logging.info("Pipeline completed successfully!")
            
        except Exception as e:
            logging.error(f"Error in Pipeline: {e}")

if __name__ == "__main__":
    pipeline = InstituteEmailPipeline()
    # Increase count if you want to scan deeper into your history
    pipeline.fetch_and_ingest(count=5)