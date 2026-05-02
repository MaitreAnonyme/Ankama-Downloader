import os
import time
import re
import json
import requests
import websocket
import keyboard
from PIL import Image

# Configuration
DEBUG_PORT = 9222
DEBUG_URL = f"http://localhost:{DEBUG_PORT}/json"
MOT_CLE_CIBLE = "Ankama Launcher"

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

def executer_js(ws, expression_js):
    ws.send(json.dumps({
        "id": 999,
        "method": "Runtime.evaluate",
        "params": {
            "expression": expression_js,
            "returnByValue": True
        }
    }))
    temps_attente = time.time()
    while time.time() - temps_attente < 2:
        try:
            msg = json.loads(ws.recv())
            if msg.get("id") == 999:
                return msg.get("result", {}).get("result", {}).get("value")
        except websocket.WebSocketTimeoutException:
            continue
    return None

def main():
    while True:
        print("\n" + "="*60)
        print("   RECHERCHE DE L'ANKAMA LAUNCHER")
        print("="*60)
        
        ws_url = None
        while not ws_url:
            ws_url = obtenir_websocket_url(MOT_CLE_CIBLE)
            if not ws_url: 
                time.sleep(2)

        print("[*] Connecté à l'Ankama Launcher !")
        ws = websocket.create_connection(ws_url)
        # Timeout très court pour lire le réseau ET écouter le clavier de manière fluide
        ws.settimeout(0.1) 

        print("1. Appuyez sur 'R' pour lancer le scan des images.")
        print("2. Ouvrez le chapitre que vous voulez lire et défilez les images.")
        print("3. Appuyez sur 'Q' une fois la lecture terminée.")

        # Attente de la touche "R"
        while True:
            if keyboard.is_pressed('r'):
                time.sleep(0.5)
                break
            elif keyboard.is_pressed('q'):
                print("Fermeture du script.")
                ws.close()
                return
            time.sleep(0.1)

        print("\n[*] Écoute réseau activée !")
        print("[!] FAITES DÉFILER LES IMAGES dans le Launcher pour les charger.")
        print("[!] Appuyez sur 'S' quand vous êtes arrivé tout en bas pour compiler le PDF.")

        # Activation du réseau sur le WebSocket
        ws.send(json.dumps({"id": 1, "method": "Network.enable"}))
        
        urls_capturees = []
        
        # Capture des URL au défilement
        while True:
            if keyboard.is_pressed('s'):
                print("\n[*] Touche 'S' détectée. Fin de la capture.")
                time.sleep(0.5)
                break

            try:
                msg = json.loads(ws.recv())
                if msg.get("method") == "Network.requestWillBeSent":
                    url = msg["params"]["request"]["url"]
                    
                    # On cherche nos fameuses images avec "imgXXX.jpg" et les paramètres de signature
                    if ".jpg" in url and "Signature=" in url and "img" in url:
                        if url not in urls_capturees:
                            urls_capturees.append(url)
                            match = re.search(r'(img\d+\.jpg)', url)
                            nom_img = match.group(1) if match else "Image"
                            print(f"  [+] Intercepté : {nom_img}")
            except websocket.WebSocketTimeoutException:
                pass

        # Désactivation du réseau
        ws.send(json.dumps({"id": 2, "method": "Network.disable"}))

        if not urls_capturees:
            print("[-] Aucune image n'a été capturée. Avez-vous bien fait défiler la page ?")
            ws.close()
            continue

        # Récupération du titre de la page (uniquement le titre principal)
        js_titre = """
        (() => {
            let title = document.querySelector('div.title');
            return title ? title.innerText.trim() : 'Titre_Inconnu';
        })()
        """
        nom_brut = executer_js(ws, js_titre) or "Titre_Inconnu"
        pdf_name = f"{re.sub(r'[\\\\/*?:\"<>|]', '', nom_brut).strip()}.pdf"
        
        ws.close()

        # Tri des URL pour garantir l'ordre dans le PDF (img001 avant img002)
        def tri_par_numero(url):
            match = re.search(r'img(\d+)\.jpg', url)
            return int(match.group(1)) if match else 9999
            
        urls_capturees.sort(key=tri_par_numero)

        print(f"\n[*] Téléchargement des {len(urls_capturees)} images capturées...")
        downloaded_images = []
        
        for url in urls_capturees:
            match = re.search(r'(img\d+\.jpg)', url)
            file_name = match.group(1) if match else f"img_temp_{time.time()}.jpg"
            
            try:
                reponse = requests.get(url, timeout=10)
                if reponse.status_code == 200:
                    with open(file_name, 'wb') as f:
                        f.write(reponse.content)
                    downloaded_images.append(file_name)
                    print(f"  [v] Téléchargé : {file_name}")
                else:
                    print(f"  [x] Erreur HTTP {reponse.status_code} sur {file_name}")
            except requests.exceptions.RequestException:
                print(f"  [x] Erreur réseau lors du téléchargement de {file_name}")

        # Compilation PDF
        if downloaded_images:
            print(f"\n[*] Compilation du fichier : {pdf_name}...")
            try:
                images_to_pdf = [Image.open(img).convert('RGB') for img in downloaded_images]
                images_to_pdf[0].save(pdf_name, save_all=True, append_images=images_to_pdf[1:])
                print(f"[+] SUCCÈS ! Fichier PDF généré avec succès.")

                # Nettoyage des images temporaires
                for img_file in downloaded_images:
                    os.remove(img_file)
                    
            except Exception as e:
                print(f"[-] Erreur lors de la compilation du PDF : {e}")
        else:
            print("[-] Échec du téléchargement des images, annulation du PDF.")

        # Pause avant de relancer la boucle
        time.sleep(2)

if __name__ == "__main__":
    main()