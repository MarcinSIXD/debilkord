DEBILKORD — pliki projektu

W PACZCE:
- debilkord.py: program okienkowy dla Ciebie i kolegów
- server.py: serwer internetowy
- requirements.txt: biblioteki instalowane automatycznie na hostingu
- render.yaml: konfiguracja wdrożenia Render

WAŻNE:
1. Serwer trzeba najpierw opublikować na hostingu. Sam plik debilkord.py nie tworzy serwera internetowego.
2. Do publikacji potrzebne jest konto na Render i repozytorium GitHub. Nie instalujesz niczego na swoim komputerze.
3. Po wdrożeniu Render poda adres, np. https://debilkord.onrender.com.
4. Otwórz debilkord.py w Notatniku i zmień wartość SERVER_URL na swój adres Render.
5. Zapisz plik. Ty i koledzy uruchamiacie tę samą wersję debilkord.py dwuklikiem.

WDROŻENIE:
- Utwórz repozytorium na GitHub i dodaj do niego wszystkie pliki z tej paczki.
- Na Render wybierz New + -> Blueprint albo New Web Service i połącz repozytorium.
- Jeśli wybierzesz Web Service ręcznie: Build Command: pip install -r requirements.txt
  Start Command: gunicorn server:app
- Po wdrożeniu skopiuj adres usługi do SERVER_URL w debilkord.py.

OGRANICZENIA PIERWSZEJ WERSJI:
- Wiadomości są przechowywane w pamięci serwera, więc mogą zniknąć po restarcie/usypianiu usługi.
- Darmowy hosting może usypiać usługę, więc pierwsze połączenie może chwilę potrwać.
- Każdy, kto zna adres serwera, może wejść na czat. Nie wysyłaj tam prywatnych danych ani haseł.
- To prototyp: nie ma jeszcze kont, haseł ani prywatnych kanałów.
