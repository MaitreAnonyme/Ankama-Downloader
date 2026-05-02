# Ankama-Downloader
A Python program in French, allowing the download of on-demand videos (mp4/mkv) and Webtoons (pdf) from the Ankama Launcher.

1.

Terminal (VOD): pip install requests websocket-client questionary

Terminal (Webtoons): pip install requests websocket-client keyboard pillow


2.

Property: C:\Users\[User]\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Ankama\Ankama Launcher

Cible: "C:\Users\[User]\AppData\Local\Programs\Ankama Launcher\Ankama Launcher.exe" --remote-debugging-port=9222


3. Launch Ankama Launcher


4.

Terminal (VOD): python VideoDownloader.py

Terminal (Webtoons): python WebtoonsDownloader.py


VideoDownloader.py :
	- Go to a video page in the launcher and return to the terminal to configure the download.
	
WebtoonsDownloader.py :
	- 1. Press 'R' to start scanning the images.
	- 2. Open the chapter you want to read and scroll through the images.
	- 3. Press 'Q' when you have finished reading.

