import os
import requests
from django.conf import settings
from django.core.management.base import BaseCommand
from apps.core.models import Komentar

try:
    from transformers import pipeline
except ImportError:
    pipeline = None


class Command(BaseCommand):
    help = 'Menarik komentar Instagram, analisis sentimen menggunakan IndoBERT (Hugging Face), dan simpan ke database'

    def add_arguments(self, parser):
        parser.add_argument(
            '--model',
            type=str,
            default=None,
            help='Nama model Hugging Face (default: dibaca dari .env INDOBERT_MODEL_NAME atau mdhugol/indonesia-bert-sentiment-classification)'
        )
        parser.add_argument(
            '--token',
            type=str,
            default=None,
            help='Instagram Graph API User Access Token (default: dibaca dari .env INSTAGRAM_ACCESS_TOKEN)'
        )
        parser.add_argument(
            '--user-id',
            type=str,
            default=None,
            help='Instagram Business Account ID (default: dibaca dari .env INSTAGRAM_USER_ID)'
        )
        parser.add_argument(
            '--max-posts',
            type=int,
            default=None,
            help='Batas maksimal jumlah postingan yang diproses (opsional)'
        )
        parser.add_argument(
            '--hybrid',
            action='store_true',
            help='Aktifkan mode hybrid dengan aturan override kata kunci (default: False, murni IndoBERT untuk skripsi)'
        )

    def handle(self, *args, **options):
        # 1. Ambil Token dan ID dari environment variable (.env) atau opsi CLI
        access_token = (
            options.get('token')
            or os.environ.get('INSTAGRAM_ACCESS_TOKEN', '').strip()
            or getattr(settings, 'INSTAGRAM_ACCESS_TOKEN', '').strip()
        )
        ig_user_id = (
            options.get('user_id')
            or os.environ.get('INSTAGRAM_USER_ID', '').strip()
            or os.environ.get('INSTAGRAM_ACCOUNT_ID', '').strip()
        )

        if not access_token or not ig_user_id:
            self.stdout.write(self.style.ERROR(
                "\n[ERROR] INSTAGRAM_ACCESS_TOKEN atau INSTAGRAM_USER_ID belum diatur!\n"
                "Pastikan kedua variabel ini sudah ditambahkan di file .env:\n"
                "  INSTAGRAM_ACCESS_TOKEN=<token_anda>\n"
                "  INSTAGRAM_USER_ID=<id_akun_anda>\n"
            ))
            return

        if pipeline is None:
            self.stdout.write(self.style.ERROR(
                "Library transformers belum terpasang. Jalankan 'pip install transformers torch' untuk menggunakan fitur ini secara lokal."
            ))
            return

        # 2. Cek koneksi database terlebih dahulu
        from django.db import connection
        try:
            connection.ensure_connection()
            db_target = f"{connection.settings_dict.get('HOST') or 'localhost'}:{connection.settings_dict.get('PORT')}"
            self.stdout.write(self.style.SUCCESS(f"Terhubung ke database: {db_target} (DB: {connection.settings_dict.get('NAME')})"))
        except Exception as conn_err:
            self.stdout.write(self.style.ERROR(
                f"\n[GAGAL KONEKSI DATABASE] Tidak dapat terhubung ke MySQL: {conn_err}\n"
                f"Penyebab & Solusi:\n"
                f"1. Jika menggunakan MySQL lokal (XAMPP): Buka XAMPP Control Panel dan klik START pada MySQL.\n"
                f"2. Jika ingin menyimpan ke Cloud: Pastikan DB_HOST, DB_PORT, DB_USER, DB_PASSWORD di .env sudah sesuai.\n"
            ))
            return

        # 3. Model IndoBERT yang digunakan
        model_name = (
            options.get('model')
            or os.environ.get('INDOBERT_MODEL_NAME', 'mdhugol/indonesia-bert-sentiment-classification').strip()
        )
        use_hybrid = options.get('hybrid', False)

        self.stdout.write(f"Memuat model IndoBERT: '{model_name}' (Mohon tunggu sebentar)...")
        if use_hybrid:
            self.stdout.write(self.style.WARNING("Mode: HYBRID (Menggunakan aturan tambahan override kata kunci)"))
        else:
            self.stdout.write(self.style.SUCCESS("Mode: MURNI INDOBERT (Hasil murni inferensi model AI)"))

        try:
            sentiment_pipeline = pipeline("sentiment-analysis", model=model_name)
        except Exception as model_err:
            self.stdout.write(self.style.ERROR(f"Gagal memuat model IndoBERT: {model_err}"))
            return

        def map_sentiment(label_raw):
            lbl = str(label_raw).upper().strip()
            # Standar dataset SmSA / IndoBERT: LABEL_0 = Positif, LABEL_1 = Netral, LABEL_2 = Negatif
            if lbl in ('LABEL_0', 'POSITIVE', 'LABEL_POSITIVE', 'POS'):
                return "POSITIVE"
            elif lbl in ('LABEL_1', 'NEUTRAL', 'LABEL_NEUTRAL', 'NEU'):
                return "NEUTRAL"
            elif lbl in ('LABEL_2', 'NEGATIVE', 'LABEL_NEGATIVE', 'NEG'):
                return "NEGATIVE"
            elif any(star in lbl for star in ('4 STAR', '5 STAR', '4 STARS', '5 STARS')):
                return "POSITIVE"
            elif any(star in lbl for star in ('1 STAR', '2 STAR', '1 STARS', '2 STARS')):
                return "NEGATIVE"
            return "NEUTRAL"

        keyword_negatif_kuat = [
            'lama sekali', 'lama bgt', 'lambat', 'lemot', 'padam', 'mati', 
            'rusak', 'kecewa', 'parah', 'gagal', 'error', 'terus menerus', 
            'terus-menerus', 'komplen', 'komplain', 'buruk', 'kurang responsif'
        ]

        def analyze_sentiment(text):
            if not text or not text.strip():
                return "NEUTRAL"

            # Jika mode hybrid diaktifkan (opsional untuk perbandingan metode skripsi)
            if use_hybrid:
                text_lower = text.lower()
                if any(kw in text_lower for kw in keyword_negatif_kuat):
                    return "NEGATIVE"

            try:
                # Menggunakan truncation=True dan max_length=512 pada tokenisasi IndoBERT (bukan slice karakter)
                result = sentiment_pipeline(text, truncation=True, max_length=512)[0]
                return map_sentiment(result.get('label'))
            except Exception as e:
                self.stdout.write(self.style.WARNING(f"Error saat prediksi IndoBERT: {e}"))
                return "NEUTRAL"

        self.stdout.write("Sedang menghubungkan ke Instagram Graph API...")
        api_version = os.environ.get('INSTAGRAM_API_VERSION', 'v20.0').strip()
        url_media = f"https://graph.facebook.com/{api_version}/{ig_user_id}/media?fields=id,caption&access_token={access_token}"

        jumlah_simpan = 0
        total_posts = 0
        max_posts = options.get('max_posts')

        # 4. Paging Postingan (/media)
        while url_media:
            try:
                # Verifikasi SSL aktif secara default (tanpa verify=False)
                res_media_resp = requests.get(url_media, timeout=30)
                res_media = res_media_resp.json()
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"Gagal terhubung ke Instagram API: {e}"))
                break

            if 'error' in res_media:
                err_msg = res_media.get('error', {}).get('message', 'Unknown error')
                self.stdout.write(self.style.ERROR(f"Error Instagram API: {err_msg}"))
                break

            posts = res_media.get('data', [])
            if not posts:
                break

            for post in posts:
                post_id = str(post.get('id'))
                caption = str(post.get('caption', 'Tanpa Caption'))
                total_posts += 1

                self.stdout.write(f"\n[Post #{total_posts} ID: {post_id}] '{caption[:40]}...'")

                url_comments = f"https://graph.facebook.com/{api_version}/{post_id}/comments?fields=id,text,username,timestamp&access_token={access_token}"

                # Paging Komentar
                while url_comments:
                    try:
                        res_comments_resp = requests.get(url_comments, timeout=30)
                        res_comments = res_comments_resp.json()
                    except Exception as e:
                        self.stdout.write(self.style.WARNING(f"Gagal mengambil komentar: {e}"))
                        break

                    if 'error' in res_comments:
                        self.stdout.write(self.style.WARNING(f"Error saat fetch komentar: {res_comments['error']}"))
                        break

                    comments = res_comments.get('data', [])
                    for comment in comments:
                        comment_id = str(comment.get('id', '')).strip()
                        username = str(comment.get('username', 'Unknown'))
                        text = str(comment.get('text', ''))

                        # Inferensi sentimen IndoBERT murni
                        sentiment_label = analyze_sentiment(text)
                        self.stdout.write(f"  @{username}: '{text[:30]}...' -> AI: {sentiment_label}")

                        # 5. Pengecekan Duplikat dengan comment_id API
                        try:
                            existing = None
                            if comment_id and hasattr(Komentar, 'comment_id'):
                                existing = Komentar.objects.filter(comment_id=comment_id).first()
                            
                            if not existing:
                                existing = Komentar.objects.filter(post_id=post_id, username=username, comment_text=text).first()

                            if existing:
                                existing.caption = caption
                                existing.sentiment = sentiment_label
                                if comment_id and hasattr(existing, 'comment_id'):
                                    existing.comment_id = comment_id
                                existing.save()
                            else:
                                create_data = {
                                    'post_id': post_id,
                                    'username': username,
                                    'caption': caption,
                                    'comment_text': text,
                                    'sentiment': sentiment_label,
                                }
                                if comment_id and hasattr(Komentar, 'comment_id'):
                                    create_data['comment_id'] = comment_id

                                Komentar.objects.create(**create_data)
                                jumlah_simpan += 1
                                self.stdout.write(self.style.SUCCESS(f"  -> Disimpan ke DB [@{username} | {sentiment_label}]"))

                        except Exception as db_err:
                            self.stdout.write(self.style.WARNING(f"  Lewati baris karena error DB: {db_err}"))

                    # Ambil halaman komentar berikutnya
                    paging_comments = res_comments.get('paging', {})
                    url_comments = paging_comments.get('next')

                if max_posts and total_posts >= max_posts:
                    self.stdout.write(f"Mencapai batas maksimal postingan ({max_posts}). Proses selesai.")
                    url_media = None
                    break

            # Ambil halaman postingan berikutnya (/media next page)
            if url_media:
                paging_media = res_media.get('paging', {})
                url_media = paging_media.get('next')

        self.stdout.write(self.style.SUCCESS(
            f"\nSinkronisasi & analisis AI IndoBERT selesai! Total postingan: {total_posts}, Komentar baru disimpan: {jumlah_simpan}"
        ))
