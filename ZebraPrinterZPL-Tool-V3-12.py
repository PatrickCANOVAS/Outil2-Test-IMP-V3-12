import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import socket
import subprocess
import platform
import json
import os
import urllib.request

# ==================================================
# CONFIG
# ==================================================
DEFAULT_PORT = 9100
IP_FILE = "ips.json"

# ==================================================
# GESTION IP JSON
# ==================================================
def charger_ips():
    if os.path.exists(IP_FILE):
        try:
            with open(IP_FILE, "r") as f:
                return json.load(f)
        except:
            return []
    return []


def sauvegarder_ip(ip):
    ips = charger_ips()
    if ip not in ips:
        ips.append(ip)
        with open(IP_FILE, "w") as f:
            json.dump(ips, f, indent=2)
        combo_ip.configure(values=ips)


# ==================================================
# ZPL
# ==================================================
def send_zpl(zpl, recv=True):
    ip = combo_ip.get()
    port = get_port()

    if not valider_ip(ip) or port is None:
        return None

    sauvegarder_ip(ip)

    try:
        with socket.create_connection((ip, port), timeout=4) as sock:
            sock.sendall(zpl.encode())

            if not recv:
                return ""

            sock.settimeout(1)
            data = b""

            while True:
                try:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                except socket.timeout:
                    break

            return data.decode(errors="ignore")

    except Exception as e:
        messagebox.showerror("Erreur Zebra", str(e))
        return None


def zpl_multilignes(texte):
    lignes = texte.split("\n")
    y = 40
    zpl = "^XA"

    for ligne in lignes:
        zpl += f"^FO40,{y}^A0N,35,35^FD{ligne}^FS"
        y += 40

    zpl += "^XZ"
    return zpl


# ==================================================
# ACTIONS
# ==================================================
def test_print():
    texte = textbox_print.get("1.0", tk.END).strip()

    if not texte:
        messagebox.showerror("Erreur", "Texte vide")
        return

    send_zpl(zpl_multilignes(texte), recv=False)


def lister_formats():
    mem = combo_memory.get()
    response = send_zpl(f"^XA^HW{mem}*^XZ")

    if not response:
        return

    list_formats.delete(0, tk.END)

    for line in response.splitlines():
        line = line.strip()
        if line and ":" in line and "bytes free" not in line:
            list_formats.insert(tk.END, line)


def supprimer_format():
    selection = list_formats.curselection()
    if not selection:
        return

    fichier = list_formats.get(selection[0])

    if not messagebox.askyesno("Confirmation", f"Supprimer {fichier} ?"):
        return

    send_zpl(f"^XA^ID{fichier}^XZ", recv=False)
    lister_formats()


def envoyer_format_test():
    zpl = """
^XA
^DFE:TEST.ZPL
^FO50,50^A0N,40,40^FDTEST FORMAT^FS
^XZ
"""
    send_zpl(zpl, recv=False)
    lister_formats()


def afficher_contenu_format():
    """Navigue vers l'URL HTTP du format ZPL sélectionné dans le mini navigateur."""
    selection = list_formats.curselection()
    if not selection:
        messagebox.showwarning("Sélection", "Sélectionnez un format dans la liste.")
        return

    fichier = list_formats.get(selection[0]).strip().split()[0]  # "E:TEST.ZPL"

    try:
        dev, reste = fichier.split(":")
        oname, otype = reste.split(".")
    except ValueError:
        messagebox.showerror("Erreur", f"Nom de fichier invalide : {fichier}")
        return

    ip = combo_ip.get().strip()
    url = f"http://{ip}/zpl?dev={dev}&oname={oname}&otype={otype}"
    naviguer_vers(url)


# Historique de navigation (fallback si tkinterweb ne gère pas go_back)
_nav_history = []
_nav_current = -1


# ==================================================
# MINI NAVIGATEUR
# ==================================================
def naviguer_vers(url=None):
    """Charge l'URL saisie dans la barre ou l'URL passée en paramètre."""
    global _nav_current

    if url:
        entry_url.delete(0, tk.END)
        entry_url.insert(0, url)
    else:
        url = entry_url.get().strip()

    if not url:
        return

    # Ajoute http:// si absent
    if not url.startswith("http://") and not url.startswith("https://"):
        url = "http://" + url
        entry_url.delete(0, tk.END)
        entry_url.insert(0, url)

    # Enregistre dans l'historique
    global _nav_history
    _nav_history = _nav_history[:_nav_current + 1]
    _nav_history.append(url)
    _nav_current = len(_nav_history) - 1

    if TKWEB_AVAILABLE:
        try:
            browser.load_url(url)
            return
        except Exception:
            pass

    _charger_texte_brut(url)


def _charger_texte_brut(url):
    """Fallback : affiche le contenu brut (texte/ZPL) si tkinterweb n'est pas dispo."""
    text_fallback.configure(state="normal")
    text_fallback.delete("1.0", tk.END)
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            contenu = response.read().decode(errors="ignore")
            text_fallback.insert(tk.END, contenu.strip())
    except Exception as e:
        text_fallback.insert(tk.END, f"Erreur : {e}")
    text_fallback.configure(state="disabled")


def naviguer_accueil():
    ip = combo_ip.get().strip()
    if valider_ip(ip):
        naviguer_vers(f"http://{ip}")
    else:
        messagebox.showwarning("IP invalide", "Saisissez une IP valide avant de naviguer.")


def on_url_enter(event):
    naviguer_vers()


def naviguer_retour():
    """Retour arrière dans l'historique de navigation."""
    global _nav_current

    # Essai natif tkinterweb d'abord
    if TKWEB_AVAILABLE:
        try:
            browser.go_back()
            return
        except Exception:
            pass
        try:
            browser.html.tk.call(browser.html, "back")
            return
        except Exception:
            pass

    # Fallback : historique manuel
    if _nav_current > 0:
        _nav_current -= 1
        url = _nav_history[_nav_current]
        entry_url.delete(0, tk.END)
        entry_url.insert(0, url)
        if TKWEB_AVAILABLE:
            try:
                browser.load_url(url)
                return
            except Exception:
                pass
        _charger_texte_brut(url)


# ==================================================
# RESEAU
# ==================================================
def executer_ping(ip):
    param = "-n" if platform.system().lower() == "windows" else "-c"
    return subprocess.run(
        ["ping", param, "1", ip],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    ).returncode == 0


def ping_ip():
    ip = combo_ip.get()
    if not valider_ip(ip):
        return

    if executer_ping(ip):
        led_status.configure(fg_color="green")
    else:
        led_status.configure(fg_color="red")


def printer_status():
    """Interroge l'imprimante via ~HS (Host Status) et affiche les infos dans une fenêtre."""
    ip = combo_ip.get()
    if not valider_ip(ip):
        messagebox.showwarning("IP invalide", "Saisissez une IP valide.")
        return

    # ── 1. Infos réseau / modèle via HTTP ────────────────────────────────────
    info = {}
    for endpoint, cle in [
        (f"http://{ip}/webconfig/config.html", "page"),
        (f"http://{ip}/printer_status.xml", "xml_status"),
        (f"http://{ip}/status",              "status_json"),
    ]:
        try:
            with urllib.request.urlopen(endpoint, timeout=3) as r:
                info[cle] = r.read().decode(errors="ignore")
            break
        except:
            pass

    # ── 2. Statut ZPL via ~HS ────────────────────────────────────────────────
    port = get_port()
    hs_lines = []
    if port:
        try:
            with socket.create_connection((ip, port), timeout=4) as sock:
                sock.sendall(b"~HS")
                sock.settimeout(1.5)
                raw = b""
                while True:
                    try:
                        chunk = sock.recv(4096)
                        if not chunk:
                            break
                        raw += chunk
                    except socket.timeout:
                        break
                hs_lines = raw.decode(errors="ignore").splitlines()
        except Exception as e:
            hs_lines = [f"Erreur ~HS : {e}"]

    # ── 3. Infos modèle via ~HI ──────────────────────────────────────────────
    hi_text = ""
    if port:
        try:
            with socket.create_connection((ip, port), timeout=4) as sock:
                sock.sendall(b"~HI")
                sock.settimeout(1.5)
                raw = b""
                while True:
                    try:
                        chunk = sock.recv(4096)
                        if not chunk:
                            break
                        raw += chunk
                    except socket.timeout:
                        break
                hi_text = raw.decode(errors="ignore").strip()
        except Exception as e:
            hi_text = f"Erreur ~HI : {e}"

    # ── 4. Fenêtre de résultat ────────────────────────────────────────────────
    win = ctk.CTkToplevel(fenetre)
    win.title(f"Status imprimante  –  {ip}")
    win.geometry("520x420")
    win.grab_set()

    ctk.CTkLabel(win, text=f"🖨  Imprimante  {ip}",
                 font=ctk.CTkFont(size=15, weight="bold")).pack(pady=(14, 4))

    txt = ctk.CTkTextbox(win, font=ctk.CTkFont(family="Courier New", size=12),
                         wrap="none", state="normal")
    txt.pack(fill="both", expand=True, padx=12, pady=8)

    # Modèle / firmware (~HI)
    if hi_text:
        txt.insert(tk.END, "── Modèle / Firmware (~HI) ──────────────────\n")
        txt.insert(tk.END, hi_text + "\n\n")

    # Statut ~HS : décodage des 3 lignes standards Zebra
    if hs_lines:
        txt.insert(tk.END, "── Statut (~HS) ──────────────────────────────\n")

        labels_l1 = [
            "Interface comm.", "En ligne", "Tête en place", "Papier présent",
            "Papier quasi vide", "Pause", "Étiquette en attente", "Erreur"
        ]
        labels_l2 = [
            "Ruban présent", "Ruban quasi vide", "Tête surchauffe",
            "Tête froide", "Imprimante défaut", "Alimentation papier",
            "Mode peeling", "Mode découpe"
        ]

        for idx, line in enumerate(hs_lines[:3]):
            line = line.strip()
            if not line:
                continue
            fields = line.split(",")
            labels = labels_l1 if idx == 0 else (labels_l2 if idx == 1 else [])
            txt.insert(tk.END, f"\n  Ligne {idx+1} brute : {line}\n")
            for i, val in enumerate(fields):
                label = labels[i] if i < len(labels) else f"Champ {i}"
                etat  = "✅ OK" if val.strip() == "0" else f"⚠  {val.strip()}"
                txt.insert(tk.END, f"    {label:<22} {etat}\n")

        if len(hs_lines) > 3:
            txt.insert(tk.END, "\n  Données supplémentaires :\n")
            for line in hs_lines[3:]:
                if line.strip():
                    txt.insert(tk.END, f"    {line}\n")

    if not hi_text and not hs_lines:
        txt.insert(tk.END, "Aucune réponse de l'imprimante.\n"
                           "Vérifiez l'IP, le port et la connexion réseau.")

    txt.configure(state="disabled")
    ctk.CTkButton(win, text="Fermer", command=win.destroy).pack(pady=(0, 10))


# ==================================================
# VALIDATION
# ==================================================
def valider_ip(ip):
    parts = ip.strip().split(".")
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def get_port():
    try:
        port = int(entry_port.get())
        if 1 <= port <= 65535:
            return port
    except:
        pass
    return None


# ==================================================
# DÉTECTION tkinterweb
# ==================================================
try:
    from tkinterweb import HtmlFrame
    TKWEB_AVAILABLE = True
except ImportError:
    TKWEB_AVAILABLE = False


# ==================================================
# UI
# ==================================================
fenetre = ctk.CTk()
fenetre.title("Zebra Manager 3.12                              –   Copyright Patrick CANOVAS 2026")
fenetre.geometry("1100x740")

# CONNEXION
frame_conn = ctk.CTkFrame(fenetre)
frame_conn.pack(fill="x", padx=10, pady=10)

combo_ip = ctk.CTkComboBox(frame_conn, values=charger_ips(), width=160)
combo_ip.pack(side="left", padx=5)

entry_port = ctk.CTkEntry(frame_conn, width=80)
entry_port.insert(0, str(DEFAULT_PORT))
entry_port.pack(side="left", padx=5)

ctk.CTkButton(frame_conn, text="Ping", command=ping_ip).pack(side="left", padx=5)

led_status = ctk.CTkLabel(frame_conn, text="", width=20, height=20,
                          corner_radius=10, fg_color="gray")
led_status.pack(side="left", padx=10)

ctk.CTkButton(frame_conn, text="Status", command=printer_status).pack(side="left", padx=5)

# PRINT
frame_print = ctk.CTkFrame(fenetre)
frame_print.pack(fill="x", padx=10, pady=5)

textbox_print = ctk.CTkTextbox(frame_print, height=80)
textbox_print.pack(fill="x", padx=5, pady=5)
textbox_print.insert("1.0", "Print ok")

ctk.CTkButton(frame_print, text="Test print", command=test_print).pack(pady=5)

# FILES (liste gauche + navigateur droite)
frame_files = ctk.CTkFrame(fenetre)
frame_files.pack(fill="both", expand=True, padx=10, pady=10)

# ── Colonne gauche ──────────────────────────────────────────────────────────
frame_left = ctk.CTkFrame(frame_files, width=300)
frame_left.pack(side="left", fill="y", padx=5, pady=5)
frame_left.pack_propagate(False)

combo_memory = ctk.CTkComboBox(frame_left, values=["R:", "E:", "A:"], width=100)
combo_memory.set("E:")
combo_memory.pack(pady=(5, 0))

ctk.CTkLabel(frame_left, text="R=RAM  E=Flash  A=SD card (option)",
             font=ctk.CTkFont(size=10), text_color="gray").pack(pady=(2, 5))

ctk.CTkButton(frame_left, text="Lister formats", command=lister_formats).pack(pady=5)

list_formats = tk.Listbox(frame_left, bg="#2b2b2b", fg="white",
                          selectbackground="#1f6aa5",
                          font=("Courier New", 11), relief="flat", borderwidth=0)
list_formats.pack(fill="both", expand=True, padx=5, pady=5)



# ── Colonne droite : mini navigateur ───────────────────────────────────────
frame_right = ctk.CTkFrame(frame_files)
frame_right.pack(side="left", fill="both", expand=True, padx=5, pady=5)

# Barre de navigation
frame_nav = ctk.CTkFrame(frame_right, fg_color="transparent")
frame_nav.pack(fill="x", padx=6, pady=(6, 2))

ctk.CTkButton(frame_nav, text="⌂", width=36, command=naviguer_accueil).pack(side="left", padx=(0, 4))

entry_url = ctk.CTkEntry(frame_nav, placeholder_text="http://...", font=ctk.CTkFont(size=12))
entry_url.pack(side="left", fill="x", expand=True, padx=4)
entry_url.bind("<Return>", on_url_enter)

ctk.CTkButton(frame_nav, text="Go", width=48, command=naviguer_vers).pack(side="left", padx=(4, 0))

# Zone de rendu
if TKWEB_AVAILABLE:
    # Navigateur HTML complet
    browser = HtmlFrame(frame_right, messages_enabled=False)
    browser.pack(fill="both", expand=True, padx=6, pady=(2, 6))
    browser.load_html("<html><body style='background:#1e1e1e;color:#888;font-family:monospace;"
                      "display:flex;align-items:center;justify-content:center;height:100vh'>"
                      "<p>Sélectionnez un format ou saisissez une URL</p></body></html>")
else:
    # Fallback texte brut si tkinterweb non installé
    info_label = ctk.CTkLabel(
        frame_right,
        text="⚠  tkinterweb non installé — affichage texte brut\n"
             "   pip install tkinterweb",
        text_color="#f0a500",
        font=ctk.CTkFont(size=11)
    )
    info_label.pack(pady=(2, 0))

    text_fallback = ctk.CTkTextbox(
        frame_right,
        font=ctk.CTkFont(family="Courier New", size=12),
        state="disabled",
        wrap="none"
    )
    text_fallback.pack(fill="both", expand=True, padx=6, pady=(2, 6))

# ==================================================
fenetre.mainloop()