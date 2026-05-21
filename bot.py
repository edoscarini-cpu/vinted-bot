import logging
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters, ConversationHandler
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from database import Database
from vinted_scraper import VintedScraper
from config import BOT_TOKEN, CHECK_INTERVAL_MINUTES

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

db = Database()
scraper = VintedScraper()

# Stati conversazione
WAITING_KEYWORD, WAITING_SIZE, WAITING_PRICE, WAITING_BRAND = range(4)

# ─── Comandi ────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    nome = update.effective_user.first_name
    testo = (
        f"👗 Ciao {nome}! Sono il tuo assistente Vinted.\n\n"
        "Ti avviserò in tempo reale quando escono nuovi vestiti "
        "che corrispondono ai tuoi criteri di ricerca!\n\n"
        "📋 *Comandi disponibili:*\n"
        "/cerca — Aggiungi una nuova ricerca\n"
        "/lista — Vedi le tue ricerche attive\n"
        "/stop — Rimuovi una ricerca\n"
        "/aiuto — Mostra questo messaggio"
    )
    await update.message.reply_text(testo, parse_mode='Markdown')

async def aiuto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)

# ─── Nuova ricerca (conversazione) ──────────────────────────────────────────

async def cerca_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔍 *Nuova ricerca*\n\n"
        "Che capo stai cercando?\n"
        "_(es. giacca invernale, maglione lana, jeans slim...)_\n\n"
        "Scrivi /annulla per interrompere.",
        parse_mode='Markdown'
    )
    return WAITING_KEYWORD

async def ricevi_keyword(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['keyword'] = update.message.text.strip()
    keyboard = [
        [InlineKeyboardButton("XS", callback_data="taglia_XS"),
         InlineKeyboardButton("S", callback_data="taglia_S"),
         InlineKeyboardButton("M", callback_data="taglia_M")],
        [InlineKeyboardButton("L", callback_data="taglia_L"),
         InlineKeyboardButton("XL", callback_data="taglia_XL"),
         InlineKeyboardButton("XXL", callback_data="taglia_XXL")],
        [InlineKeyboardButton("Qualsiasi taglia", callback_data="taglia_qualsiasi")],
    ]
    await update.message.reply_text(
        "📏 Seleziona la taglia:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return WAITING_SIZE

async def ricevi_taglia(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    taglia = query.data.replace("taglia_", "")
    context.user_data['taglia'] = None if taglia == 'qualsiasi' else taglia

    await query.edit_message_text(
        "💶 Qual è il prezzo massimo che vuoi spendere?\n"
        "_(scrivi solo il numero, es. 25)_\n\n"
        "Scrivi *0* per nessun limite.",
        parse_mode='Markdown'
    )
    return WAITING_PRICE

async def ricevi_prezzo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    testo = update.message.text.strip()
    try:
        prezzo = float(testo.replace(',', '.'))
        context.user_data['prezzo_max'] = None if prezzo == 0 else prezzo
    except ValueError:
        await update.message.reply_text("⚠️ Inserisci un numero valido (es. 30 oppure 0 per nessun limite).")
        return WAITING_PRICE

    await update.message.reply_text(
        "👕 Vuoi filtrare per brand? _(es. Zara, H&M, Nike...)_\n\n"
        "Scrivi il brand oppure /salta per ignorarlo.",
        parse_mode='Markdown'
    )
    return WAITING_BRAND

async def ricevi_brand(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['brand'] = update.message.text.strip()
    await salva_ricerca(update, context)
    return ConversationHandler.END

async def salta_brand(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['brand'] = None
    await salva_ricerca(update, context)
    return ConversationHandler.END

async def salva_ricerca(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    keyword = context.user_data.get('keyword')
    taglia = context.user_data.get('taglia')
    prezzo_max = context.user_data.get('prezzo_max')
    brand = context.user_data.get('brand')

    search_id = db.aggiungi_ricerca(user_id, keyword, taglia, prezzo_max, brand)

    riepilogo = (
        f"✅ *Ricerca salvata!*\n\n"
        f"🔍 Keyword: *{keyword}*\n"
        f"📏 Taglia: *{taglia or 'Qualsiasi'}*\n"
        f"💶 Prezzo max: *{'€' + str(prezzo_max) if prezzo_max else 'Nessun limite'}*\n"
        f"👕 Brand: *{brand or 'Qualsiasi'}*\n\n"
        f"Ti avviserò appena trovo qualcosa! 🔔"
    )
    await update.message.reply_text(riepilogo, parse_mode='Markdown')

async def annulla(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Ricerca annullata.")
    return ConversationHandler.END

# ─── Lista ricerche ──────────────────────────────────────────────────────────

async def lista_ricerche(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    ricerche = db.get_ricerche(user_id)

    if not ricerche:
        await update.message.reply_text(
            "📭 Non hai ricerche attive.\nUsa /cerca per aggiungerne una!"
        )
        return

    testo = "📋 *Le tue ricerche attive:*\n\n"
    for r in ricerche:
        testo += (
            f"*#{r['id']}* — {r['keyword']}\n"
            f"   📏 {r['taglia'] or 'Qualsiasi taglia'} | "
            f"💶 {'max €' + str(r['prezzo_max']) if r['prezzo_max'] else 'Nessun limite'} | "
            f"👕 {r['brand'] or 'Qualsiasi brand'}\n\n"
        )
    testo += "Usa /stop per rimuovere una ricerca."
    await update.message.reply_text(testo, parse_mode='Markdown')

# ─── Stop ricerca ────────────────────────────────────────────────────────────

async def stop_ricerca(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    ricerche = db.get_ricerche(user_id)

    if not ricerche:
        await update.message.reply_text("📭 Non hai ricerche attive.")
        return

    keyboard = []
    for r in ricerche:
        label = f"#{r['id']} — {r['keyword']} ({r['taglia'] or 'any'})"
        keyboard.append([InlineKeyboardButton(label, callback_data=f"elimina_{r['id']}")])
    keyboard.append([InlineKeyboardButton("❌ Annulla", callback_data="elimina_annulla")])

    await update.message.reply_text(
        "Quale ricerca vuoi rimuovere?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def conferma_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "elimina_annulla":
        await query.edit_message_text("👍 Operazione annullata.")
        return

    search_id = int(query.data.replace("elimina_", ""))
    db.rimuovi_ricerca(search_id)
    await query.edit_message_text(f"✅ Ricerca #{search_id} rimossa.")

# ─── Scheduler: controlla nuovi annunci ─────────────────────────────────────

async def controlla_annunci(app: Application):
    logger.info("Controllo nuovi annunci Vinted...")
    tutte_ricerche = db.get_tutte_ricerche()

    for ricerca in tutte_ricerche:
        try:
            annunci = scraper.cerca(
                keyword=ricerca['keyword'],
                taglia=ricerca['taglia'],
                prezzo_max=ricerca['prezzo_max'],
                brand=ricerca['brand']
            )

            for annuncio in annunci:
                if not db.annuncio_visto(annuncio['id'], ricerca['id']):
                    db.segna_visto(annuncio['id'], ricerca['id'])

                    condizione_emoji = {
                        'new': '🆕', 'good': '👍', 'satisfactory': '👌'
                    }.get(annuncio.get('condition', ''), '📦')

                    messaggio = (
                        f"🛍 *Nuovo articolo trovato!*\n\n"
                        f"*{annuncio['title']}*\n"
                        f"💶 Prezzo: *€{annuncio['price']}*\n"
                        f"📏 Taglia: {annuncio.get('size', 'N/D')}\n"
                        f"👕 Brand: {annuncio.get('brand', 'N/D')}\n"
                        f"{condizione_emoji} Condizione: {annuncio.get('condition_label', 'N/D')}\n"
                        f"🔍 Ricerca: _{ricerca['keyword']}_\n\n"
                        f"👉 [Vedi su Vinted]({annuncio['url']})"
                    )

                    await app.bot.send_message(
                        chat_id=ricerca['user_id'],
                        text=messaggio,
                        parse_mode='Markdown',
                        disable_web_page_preview=False
                    )

        except Exception as e:
            logger.error(f"Errore ricerca {ricerca['id']}: {e}")

# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # Conversazione /cerca
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler('cerca', cerca_start)],
        states={
            WAITING_KEYWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, ricevi_keyword)],
            WAITING_SIZE: [CallbackQueryHandler(ricevi_taglia, pattern='^taglia_')],
            WAITING_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, ricevi_prezzo)],
            WAITING_BRAND: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, ricevi_brand),
                CommandHandler('salta', salta_brand),
            ],
        },
        fallbacks=[CommandHandler('annulla', annulla)],
    )

    app.add_handler(CommandHandler('start', start))
    app.add_handler(CommandHandler('aiuto', aiuto))
    app.add_handler(CommandHandler('lista', lista_ricerche))
    app.add_handler(CommandHandler('stop', stop_ricerca))
    app.add_handler(CallbackQueryHandler(conferma_stop, pattern='^elimina_'))
    app.add_handler(conv_handler)

    # Scheduler
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        controlla_annunci,
        'interval',
        minutes=CHECK_INTERVAL_MINUTES,
        args=[app]
    )
    scheduler.start()

    logger.info("Bot avviato! In ascolto...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()
