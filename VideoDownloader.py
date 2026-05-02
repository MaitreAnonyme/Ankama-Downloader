import requests
import websocket
import json
import subprocess
import time
import os
import re
from urllib.parse import urljoin
import questionary

# Configuration
DEBUG_PORT = 9222
DEBUG_URL = f"http://localhost:{DEBUG_PORT}/json"
MOT_CLE_CIBLE = "Ankama Launcher"

DOSSIER_ACTUEL = os.path.dirname(os.path.abspath(__file__))
CHEMIN_YTDLP = os.path.join(DOSSIER_ACTUEL, "yt-dlp.exe")
CHEMIN_MKVMERGE = os.path.join(DOSSIER_ACTUEL, "mkvmerge.exe")

def obtenir_websocket_url(mot_cle):
    try:
        reponse = requests.get(DEBUG_URL)
        for cible in reponse.json():
            titre_cible = cible.get("title", "")
            if mot_cle.lower() in titre_cible.lower() and "webSocketDebuggerUrl" in cible:
                return cible["webSocketDebuggerUrl"]
        return None
    except requests.exceptions.ConnectionError:
        print(f"[-] En attente de l'ouverture du logiciel sur le port {DEBUG_PORT}...")
        return None

def determiner_tags_sous_titre(langue_dossier, nom_piste):
    """Détermine les tags MkvMerge (Code langue et Flag Malentendant)."""
    l = langue_dossier.lower()
    n = nom_piste.lower()
    
    is_sdh = "sdh" in l or "sdh" in n or "malentendant" in n or "sme" in n
    
    if "fr" in l: return "fr", is_sdh
    elif "en" in l: return "en", is_sdh
    elif "es" in l: return "es", is_sdh
    elif "pt" in l: return "pt", is_sdh
    elif "it" in l: return "it", is_sdh
    return l, is_sdh

def nettoyer_nom_langue(nom):
    """Nettoie les erreurs d'encodage et préserve les mentions SME."""
    nom_propre = nom.encode('latin1').decode('utf-8', 'ignore')
    suffixe_sme = " SME" if "sme" in nom_propre.lower() else ""
    
    if "frana" in nom_propre.lower() or "fran" in nom_propre.lower(): return f"Français{suffixe_sme}"
    if "espa" in nom_propre.lower(): return f"Español{suffixe_sme}"
    if "portug" in nom_propre.lower(): return f"Português{suffixe_sme}"
    return nom_propre

def nettoyer_nom_fichier(nom):
    nom_propre = nom.replace(':', ' -')
    return re.sub(r'[\\/*?"<>|]', "", nom_propre).strip()

def menu_interactif_master(url_master):
    nom_fichier = "hls.m3u8" if "hls.m3u8" in url_master else "master.m3u8"
    print(f"\n[*] Lecture des options dans le {nom_fichier}...")
    try:
        reponse = requests.get(url_master, timeout=5)
        lignes = reponse.text.splitlines()
    except requests.exceptions.RequestException:
        print(f"  [-] Impossible de lire le {nom_fichier}. Utilisation de l'URL par défaut.")
        return {"video": url_master, "audios": [], "subs": []}

    audios_disponibles = []
    videos_disponibles = []
    subs_disponibles = []

    for i, ligne in enumerate(lignes):
        if ligne.startswith('#EXT-X-MEDIA:TYPE=AUDIO'):
            nom = re.search(r'NAME="([^"]+)"', ligne)
            uri = re.search(r'URI="([^"]+)"', ligne)
            lang = re.search(r'LANGUAGE="([^"]+)"', ligne)
            if nom and uri:
                audios_disponibles.append({
                    'nom': nettoyer_nom_langue(nom.group(1)), 
                    'uri': urljoin(url_master, uri.group(1)),
                    'langue': lang.group(1) if lang else "und"
                })
                
        elif ligne.startswith('#EXT-X-MEDIA:TYPE=SUBTITLES'):
            nom = re.search(r'NAME="([^"]+)"', ligne)
            uri = re.search(r'URI="([^"]+)"', ligne)
            lang = re.search(r'LANGUAGE="([^"]+)"', ligne)
            if nom and uri:
                subs_disponibles.append({
                    'nom': nettoyer_nom_langue(nom.group(1)), 
                    'uri': urljoin(url_master, uri.group(1)),
                    'langue': lang.group(1) if lang else "und"
                })

        elif ligne.startswith('#EXT-X-STREAM-INF'):
            match_res = re.search(r'RESOLUTION=([^,]+)', ligne)
            res = match_res.group(1) if match_res else "Inconnue"
            if i + 1 < len(lignes):
                uri_suivante = lignes[i+1].strip()
                if uri_suivante and not uri_suivante.startswith('#'):
                    videos_disponibles.append({
                        'resolution': res, 
                        'uri': urljoin(url_master, uri_suivante)
                    })

    audios_choisis = []
    subs_choisis = []
    video_choisie = url_master

    if audios_disponibles:
        choix_urls_audio = questionary.checkbox(
            "Sélectionnez les langues AUDIO à télécharger :",
            choices=[questionary.Choice(title=a['nom'], value=a['uri']) for a in audios_disponibles],
            instruction="(Espace = Cocher | Entrée = Valider)"
        ).ask()
        if choix_urls_audio:
            audios_choisis = [a for a in audios_disponibles if a['uri'] in choix_urls_audio]

    if subs_disponibles:
        choix_urls_subs = questionary.checkbox(
            "Sélectionnez les SOUS-TITRES à télécharger :",
            choices=[questionary.Choice(title=s['nom'], value=s['uri']) for s in subs_disponibles],
            instruction="(Espace = Cocher | Entrée = Valider)"
        ).ask()
        if choix_urls_subs:
            subs_choisis = [s for s in subs_disponibles if s['uri'] in choix_urls_subs]

    if videos_disponibles:
        choix_video = questionary.select(
            "Sélectionnez la RÉSOLUTION VIDÉO :",
            choices=[questionary.Choice(title=v['resolution'], value=v['uri']) for v in videos_disponibles],
            instruction="(Flèches = Naviguer | Entrée = Valider)"
        ).ask()
        if choix_video:
            video_choisie = choix_video

    return {"video": video_choisie, "audios": audios_choisis, "subs": subs_choisis}

def optimiser_urls(urls_interceptees):
    print("\n[*] Analyse des flux interceptés...")
    
    for url in urls_interceptees:
        if "master.m3u8" in url or "hls.m3u8" in url:
            nom = "hls.m3u8" if "hls.m3u8" in url else "master.m3u8"
            print(f"  [+] Flux '{nom}' détecté directement !")
            return menu_interactif_master(url)
            
    url_ref = urls_interceptees[0]
    base_url = url_ref.split('?')[0]
    params = url_ref.split('?')[1] if '?' in url_ref else ""
    suffixe_params = f"?{params}" if params else ""
    parties = base_url.split('/')
    
    noms_possibles = ["master.m3u8", "hls.m3u8"]
    urls_a_tester = []
    
    for nom in noms_possibles:
        parties_test1 = parties.copy()
        parties_test1[-1] = nom
        urls_a_tester.append("/".join(parties_test1) + suffixe_params)
        
        parties_test2 = parties.copy()
        if len(parties_test2) > 1:
            parties_test2.pop(-2)
            parties_test2[-1] = nom
            urls_a_tester.append("/".join(parties_test2) + suffixe_params)
    
    for url in urls_a_tester:
        try:
            reponse = requests.get(url, timeout=3)
            if reponse.status_code == 200 and "#EXTM3U" in reponse.text and "#EXT-X-STREAM-INF" in reponse.text:
                nom_trouve = "hls.m3u8" if "hls.m3u8" in url else "master.m3u8"
                print(f"  [+] '{nom_trouve}' caché trouvé sur le serveur.")
                return menu_interactif_master(url)
        except requests.exceptions.RequestException:
            pass
            
    playlists = [u for u in urls_interceptees if "playlist.m3u8" in u]
    if len(playlists) > 1:
        print(f"  [*] {len(playlists)} flux 'playlist.m3u8' détectés.")
        return {
            "video": playlists[0], 
            "audios": [{"uri": p, "langue": "und", "nom": "Audio Supp" } for p in playlists[1:]],
            "subs": []
        }
        
    print("  [-] Impossible d'optimiser. Utilisation du flux original.")
    return {"video": urls_interceptees[0], "audios": [], "subs": []}

def telecharger_sous_titres_hls(subs_choisis, nom_base):
    sous_titres_telecharges = []
    if not subs_choisis:
        return sous_titres_telecharges
        
    print(f"\n[*] Téléchargement des sous-titres...")
    for sub in subs_choisis:
        try:
            # 1. Optimisation Ankama : le fichier .vtt a souvent le nom exact de la playlist
            url_vtt = sub['uri'].replace('.m3u8', '.vtt')
            rep_vtt = requests.get(url_vtt, timeout=5)
            
            # 2. Fallback Standard HLS : on lit la playlist si le remplacement n'a pas marché
            if rep_vtt.status_code != 200 and sub['uri'].endswith('.m3u8'):
                rep_m3u8 = requests.get(sub['uri'], timeout=5)
                if rep_m3u8.status_code == 200:
                    for ligne in rep_m3u8.text.splitlines():
                        if ligne and not ligne.startswith('#'):
                            url_vtt_alt = urljoin(sub['uri'], ligne.strip())
                            rep_vtt = requests.get(url_vtt_alt, timeout=5)
                            break
            
            if rep_vtt.status_code == 200:
                # CORRECTION DU BUG : On génère un tag dynamique SDH pour éviter l'écrasement de fichier
                _, is_sdh = determiner_tags_sous_titre(sub['langue'], sub['nom'])
                tag_fichier = f"{sub['langue']}-SDH" if is_sdh else sub['langue']
                
                nom_fichier = f"{nom_base}_{tag_fichier}.vtt"
                chemin_vtt = os.path.join(DOSSIER_ACTUEL, nom_fichier)
                
                with open(chemin_vtt, 'wb') as f:
                    f.write(rep_vtt.content)
                    
                print(f"  [+] Téléchargé : {sub['nom']} (Tag: {tag_fichier})")
                sous_titres_telecharges.append({
                    "langue": sub['langue'], 
                    "chemin": chemin_vtt,
                    "nom": sub['nom']
                })
            else:
                print(f"  [-] Impossible de trouver le fichier VTT pour : {sub['nom']}")
        except requests.exceptions.RequestException:
            print(f"  [-] Erreur réseau lors de la récupération de : {sub['nom']}")
            
    return sous_titres_telecharges

def analyser_url_et_telecharger(urls_interceptees, titre_page=None):
    if not os.path.exists(CHEMIN_YTDLP):
        print(f"\n[-] ERREUR : yt-dlp.exe est introuvable.")
        return
        
    structure_flux = optimiser_urls(urls_interceptees)
    url_video = structure_flux["video"]
    audios_selectionnes = structure_flux["audios"]
    subs_selectionnes = structure_flux["subs"]
    
    # --- 1. EXTRACTION DU TITRE ---
    if titre_page:
        nom_base = nettoyer_nom_fichier(titre_page)
    else:
        parties_url = url_video.split('?')[0].split('/')
        try:
            if "SME" in parties_url:
                index_sme = parties_url.index("SME")
                episode_url = parties_url[index_sme + 1]
                titre_url = parties_url[index_sme - 1]
            else:
                episode_url = parties_url[-2]
                titre_url = parties_url[-3]
            nom_base = f"{nettoyer_nom_fichier(titre_url)} - {episode_url}"
        except Exception:
            nom_base = "Video_Ankama"

    print(f"\n[+] Titre finalisé : {nom_base}")

    # --- 2. TÉLÉCHARGEMENT DE LA MINIATURE (THUMBNAIL) ---
    chemin_thumb = None
    fichiers_a_nettoyer = []
    
    match_id = re.search(r'/videos/([^/]+)/', url_video)
    if match_id:
        identifiant = match_id.group(1)
        url_thumb = f"https://vod.cdn.ankama.com/videos/{identifiant}/thumb.jpg"
        print(f"[*] Récupération de la miniature (ID: {identifiant})...")
        try:
            rep_thumb = requests.get(url_thumb, timeout=5)
            if rep_thumb.status_code == 200:
                chemin_thumb = os.path.join(DOSSIER_ACTUEL, "cover.jpg")
                with open(chemin_thumb, 'wb') as f:
                    f.write(rep_thumb.content)
                fichiers_a_nettoyer.append(chemin_thumb)
                print("  [+] Miniature téléchargée avec succès.")
        except requests.exceptions.RequestException:
            print("  [-] Miniature introuvable sur le CDN.")

    # --- 3. TÉLÉCHARGEMENT DES SOUS-TITRES ---
    sous_titres = telecharger_sous_titres_hls(subs_selectionnes, nom_base)

    # --- 4. TÉLÉCHARGEMENT FLUX AUDIO/VIDÉO ---
    nom_video_brute = f"{nom_base} - Video_Brute.mkv"
    chemin_video_brute = os.path.join(DOSSIER_ACTUEL, nom_video_brute)
    print(f"\n[+] Téléchargement de la vidéo brute...")
    subprocess.run([CHEMIN_YTDLP, url_video, "--remux-video", "mkv", "-o", chemin_video_brute])
    if os.path.exists(chemin_video_brute):
        fichiers_a_nettoyer.append(chemin_video_brute)
    else:
        print("\n[-] ERREUR CRITIQUE : yt-dlp n'a pas pu télécharger la vidéo.")
        return

    fichiers_audios = []
    for a in audios_selectionnes:
        chemin_audio = os.path.join(DOSSIER_ACTUEL, f"{nom_base} - Audio_{a['langue']}.mkv")
        print(f"\n[+] Téléchargement de l'audio ({a['nom']})...")
        subprocess.run([CHEMIN_YTDLP, a['uri'], "--remux-video", "mkv", "-o", chemin_audio])
        if os.path.exists(chemin_audio):
            fichiers_audios.append({"chemin": chemin_audio, "langue": a['langue'], "nom": a['nom']})
            fichiers_a_nettoyer.append(chemin_audio)

    # --- 5. FUSION GLOBALE ET NETTOYAGE ---
    if os.path.exists(CHEMIN_MKVMERGE):
        tag_audio = " [Multi-Audio]" if len(fichiers_audios) > 1 else ""
        tag_subs = " [Multi-Subs]" if len(sous_titres) > 1 else ""
        
        nom_fichier_final = f"{nom_base}{tag_audio}{tag_subs}.mkv"
        chemin_final = os.path.join(DOSSIER_ACTUEL, nom_fichier_final)
        
        print(f"\n[*] Muxing final des flux avec mkvmerge...")
        commande_merge = [CHEMIN_MKVMERGE, "-o", chemin_final]
        
        if fichiers_audios:
            commande_merge.append("--no-audio")
            
        commande_merge.append(chemin_video_brute)
        
        for aud in fichiers_audios:
            commande_merge.extend([
                "--language", f"0:{aud['langue']}",
                "--track-name", f"0:{aud['nom']}",
                aud['chemin']
            ])
            
        for sub in sous_titres:
            lang_code, is_sdh = determiner_tags_sous_titre(sub['langue'], sub['nom'])
            commande_merge.extend(["--language", f"0:{lang_code}"])
            flag_sdh = "yes" if is_sdh else "no"
            commande_merge.extend(["--hearing-impaired-flag", f"0:{flag_sdh}"])
            commande_merge.extend(["--track-name", f"0:{sub['nom']}"]) 
            commande_merge.append(sub['chemin'])
            fichiers_a_nettoyer.append(sub['chemin'])
            
        if chemin_thumb and os.path.exists(chemin_thumb):
            commande_merge.extend(["--attachment-name", "cover.jpg", "--attachment-mime-type", "image/jpeg", "--attach-file", chemin_thumb])
            
        resultat_merge = subprocess.run(commande_merge)
        
        if resultat_merge.returncode == 0:
            print(f"[+] Fichier final prêt : {nom_fichier_final}")
            print("\n[*] Nettoyage des fichiers temporaires...")
            for f in fichiers_a_nettoyer:
                try:
                    if os.path.exists(f): os.remove(f)
                except Exception:
                    pass
            print("  [+] Nettoyage terminé.")
        else:
            print("\n[-] Erreur lors de la fusion avec mkvmerge.")
    else:
        print(f"\n[-] ATTENTION : mkvmerge.exe introuvable.")

def ecouter_reseau():
    ws_url = None
    print(f"[*] Recherche de la fenêtre '{MOT_CLE_CIBLE}'...")
    while not ws_url:
        ws_url = obtenir_websocket_url(MOT_CLE_CIBLE)
        if not ws_url: time.sleep(2)
            
    print("[*] Fenêtre trouvée ! En attente de la vidéo...")
    ws = websocket.create_connection(ws_url)
    ws.settimeout(0.5)
    ws.send(json.dumps({"id": 1, "method": "Network.enable"}))
    
    urls_trouvees = []
    temps_premier = None
    
    try:
        while True:
            try:
                message = json.loads(ws.recv())
                if message.get("method") == "Network.requestWillBeSent":
                    url = message["params"]["request"]["url"]
                    if ".m3u8" in url and url not in urls_trouvees:
                        urls_trouvees.append(url)
                        if not temps_premier:
                            print("\n[+] Flux détecté ! Vérification...")
                            temps_premier = time.time()
            except websocket.WebSocketTimeoutException:
                pass
                
            if temps_premier and (time.time() - temps_premier > 2.0):
                ws.send(json.dumps({
                    "id": 999,
                    "method": "Runtime.evaluate",
                    "params": {
                        "expression": "(() => { let s = document.getElementById('serie-title'); let t = document.getElementById('super-title'); if(s && t) return s.innerText.trim() + ' - ' + t.innerText.trim(); return null; })()",
                        "returnByValue": True
                    }
                }))
                
                titre_page = None
                temps_attente = time.time()
                while time.time() - temps_attente < 2:
                    try:
                        msg_titre = json.loads(ws.recv())
                        if msg_titre.get("id") == 999:
                            titre_page = msg_titre.get("result", {}).get("result", {}).get("value")
                            break
                    except websocket.WebSocketTimeoutException:
                        continue
                        
                ws.close()
                analyser_url_et_telecharger(urls_trouvees, titre_page)
                break
    except KeyboardInterrupt:
        ws.close()
        raise

def boucle_principale():
    try:
        while True:
            print("\n" + "="*60)
            print("   [>>>] PRÊT POUR L'ÉPISODE SUIVANT [<<<]")
            print("="*60 + "\n")
            ecouter_reseau()
            time.sleep(3)
    except KeyboardInterrupt:
        print("\n\n[*] Arrêt du script.")

if __name__ == "__main__":
    boucle_principale()