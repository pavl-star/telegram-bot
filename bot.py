import os
import asyncio
import requests
from telethon import TelegramClient, events

# =========================
# SECRETS
# =========================
API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
PHONE_NUMBER = os.environ["PHONE_NUMBER"]

SOURCE_INVITE = os.environ["SOURCE_INVITE"]
MODERATION_CHANNEL = os.environ["MODERATION_CHANNEL"]
FINAL_CHANNEL = os.environ["FINAL_CHANNEL"]

# =========================
client = TelegramClient("user_session", API_ID, API_HASH)

# =========================
# TRANSLATION
# =========================
def translate_to_italian(text):
    if not text:
        return ""
    try:
        r = requests.get(
            "https://api.mymemory.translated.net/get",
            params={"q": text, "langpair": "ru|it"},
            timeout=10
        )
        return r.json()["responseData"]["translatedText"]
    except:
        return text

import html

# =========================
# SOCIAL FOOTER
# =========================
def add_footer(text):
    # Escape regular text to be safe for HTML
    safe_text = html.escape(text)
    footer = (
        "\n\n— — —\n"
        "I nostri canali:\n\n"
        "• <a href='https://t.me/c1lo_stretto'>Telegram</a>\n"
        "• <a href='https://youtube.com/@clostretto?si=GmrNaHwIbCc7M4ul'>YouTube</a>\n"
        "• <a href='https://x.com/c1lo_stretto?s=11'>X Twitter</a>\n"
        "• <a href='https://www.instagram.com/c1lo_stretto?igsh=MTFtejkwaDZreTB4YQ%3D%3D&utm_source=qr'>Instagram</a>\n"
        "• <a href='https://www.tiktok.com/@c1lo_stretto?_t=8sVoN5dGdcY&_r=1'>TikTok</a>"
    )
    return safe_text + footer

# =========================
async def main():
    await client.start(PHONE_NUMBER, password=lambda: os.environ.get("TELEGRAM_PASSWORD") or "")

    source = await client.get_entity(SOURCE_INVITE)
    moderation = await client.get_entity(MODERATION_CHANNEL)

    print("✅ Bot started")

    # =========================
    # STEP 1 — FROM SOURCE OR MANUAL FORWARD → MODERATION
    # =========================
    @client.on(events.NewMessage(chats=moderation))
    async def manual_forward_handler(event):
        # Якщо це медіа-група (альбом), ми обробляємо її тільки раз (на першому повідомленні)
        if event.grouped_id:
            return

        # Якщо повідомлення переслане (forwarded) і воно ще не перекладене (немає нашого футера)
        if event.fwd_from and "I nostri canali:" not in (event.text or ""):
            translated = translate_to_italian(event.message.raw_text)
            final_text = add_footer(translated)

            # Видаляємо оригінальне переслане повідомлення
            await event.delete()

            # Надсилаємо нове перекладене повідомлення в той же канал модерації
            await client.send_message(
                moderation,
                final_text,
                file=event.message.media,
                parse_mode="html"
            )
            print("➡ Manual forward translated")

    @client.on(events.NewMessage(chats=source))
    async def source_handler(event):
        # Додаємо логування, щоб бачити чи приходить повідомлення взагалі
        print(f"DEBUG: New message from source: {event.id}, text: {event.text[:20] if event.text else 'No text'}")
        
        # Якщо це частина альбому, пропускаємо (буде оброблено через альбомний хендлер)
        if event.grouped_id:
            print(f"DEBUG: Skipping source handler for grouped_id: {event.grouped_id}")
            return

        if not event.message.raw_text and not event.message.media:
            print("DEBUG: Empty message, skipping")
            return

        translated = translate_to_italian(event.message.raw_text)
        final_text = add_footer(translated)

        await client.send_message(
            moderation,
            final_text,
            file=event.message.media,
            parse_mode="html"
        )

        print("➡ Sent to moderation")

    # --- ALBUM HANDLER (for groups of photos/videos) ---
    @client.on(events.Album(chats=[source, moderation]))
    async def album_handler(event):
        try:
            # Отримуємо ID чатів для порівняння
            source_peer = await client.get_input_entity(source)
            moderation_peer = await client.get_input_entity(moderation)
            
            def get_id(peer):
                return getattr(peer, 'channel_id', getattr(peer, 'user_id', getattr(peer, 'chat_id', None)))

            src_id = get_id(source_peer)
            mod_id = get_id(moderation_peer)
            
            event_chat_id = event.chat_id
            
            def normalize_id(id_val):
                if id_val is None: return None
                s = str(id_val)
                if s.startswith('-100'): s = s[4:]
                elif s.startswith('-'): s = s[1:]
                return int(s)

            norm_event_id = normalize_id(event_chat_id)
            norm_src_id = normalize_id(src_id)
            norm_mod_id = normalize_id(mod_id)

            print(f"DEBUG: Album from {event_chat_id} (norm: {norm_event_id}), Source: {norm_src_id}, Mod: {norm_mod_id}")

            # Якщо це з джерела АБО ручний форвард в модерацію
            is_from_source = (norm_event_id == norm_src_id)
            is_manual_forward = (norm_event_id == norm_mod_id and event.messages[0].fwd_from)

            if is_from_source or is_manual_forward:
                # Перекладаємо підпис альбому
                translated = translate_to_italian(event.text or "")
                final_text = add_footer(translated)
                
                if is_manual_forward:
                    # Видаляємо оригінальний альбом
                    await event.delete()
                
                # Надсилаємо новий альбом
                await client.send_message(
                    moderation,
                    final_text,
                    file=event.messages,
                    parse_mode="html"
                )
                print(f"➡ Album processed (Source: {is_from_source}, Manual: {is_manual_forward})")
        except Exception as e:
            print(f"❌ Album error: {e}")

    # =========================
    # STEP 2 — MODERATION (REPLY)
    # =========================
    @client.on(events.NewMessage(chats=moderation))
    async def moderation_handler(event):
        if not event.is_reply:
            return

        reply = await event.get_reply_message()

        if event.text.strip() == "1":
            try:
                # Using HTML as requested with the specified links
                footer = (
                    "\n\n— — —\n"
                    "I nostri canali:\n\n"
                    "• <a href='https://t.me/c1lo_stretto'>Telegram</a>\n"
                    "• <a href='https://youtube.com/@clostretto?si=GmrNaHwIbCc7M4ul'>YouTube</a>\n"
                    "• <a href='https://x.com/c1lo_stretto?s=11'>X Twitter</a>\n"
                    "• <a href='https://www.instagram.com/c1lo_stretto?igsh=MTFtejkwaDZreTB4YQ%3D%3D&utm_source=qr'>Instagram</a>\n"
                    "• <a href='https://www.tiktok.com/@c1lo_stretto?_t=8sVoN5dGdcY&_r=1'>TikTok</a>"
                )
                
                # Check if it's an album (grouped_id)
                if reply.grouped_id:
                    # Fetch all messages in the album
                    album_messages = await client.get_messages(
                        moderation,
                        ids=None,
                        min_id=reply.id - 10,
                        max_id=reply.id + 10
                    )
                    # Filter only messages from the same album
                    album_messages = [m for m in album_messages if m and m.grouped_id == reply.grouped_id]
                    # Sort messages by ID to preserve order
                    album_messages.sort(key=lambda m: m.id)
                    
                    # Get the caption from the first message with text
                    text_only = ""
                    for m in album_messages:
                        if m.raw_text:
                            text_only = m.raw_text.split("— — —")[0].strip()
                            break
                    
                    final_text = html.escape(text_only) + footer
                    
                    await client.send_message(
                        FINAL_CHANNEL,
                        final_text,
                        file=album_messages,
                        parse_mode="html"
                    )
                    
                    # Delete all messages in the album from moderation
                    for m in album_messages:
                        await m.delete()
                else:
                    # Single message logic
                    text_only = reply.raw_text.split("— — —")[0].strip()
                    final_text = html.escape(text_only) + footer
                    
                    await client.send_message(
                        FINAL_CHANNEL,
                        final_text,
                        file=reply.media,
                        parse_mode="html"
                    )
                    await reply.delete()
                
                await event.delete()
                print("✅ Approved and sent to final channel (with album support)")
            except Exception as e:
                print(f"❌ Approval failure: {e}")
                try:
                    # Fallback to plain text if everything else fails
                    await client.send_message(
                        FINAL_CHANNEL,
                        reply.raw_text,
                        file=reply.media
                    )
                    await reply.delete()
                    await event.delete()
                    print("✅ Sent as raw text")
                except Exception as e2:
                    print(f"❌ Critical failure: {e2}")

        elif event.text.strip() == "2":
            try:
                if reply.grouped_id:
                    # Delete whole album
                    album_messages = await client.get_messages(
                        moderation,
                        ids=None,
                        min_id=reply.id - 10,
                        max_id=reply.id + 10
                    )
                    album_messages = [m for m in album_messages if m and m.grouped_id == reply.grouped_id]
                    for m in album_messages:
                        await m.delete()
                else:
                    await reply.delete()
                
                await event.delete()
                print("❌ Deleted (with album support)")
            except Exception as e:
                print(f"❌ Deletion failure: {e}")

    await client.run_until_disconnected()

# =========================
if __name__ == "__main__":
    asyncio.run(main())
