import os

import subprocess

import requests

import time

import csv

import shutil

from datetime import datetime, timedelta



# --- CONFIGURATION ---

BASE_PATH = r"C:\MonProjetPCD"

SONAR_SCANNER_BIN = r"C:\Users\fatma\Downloads\sonar-scanner-cli-6.2.1.4610-windows-x64\sonar-scanner-6.2.1.4610-windows-x64\bin\sonar-scanner.bat"

SONAR_URL = "http://localhost:9000"

SONAR_TOKEN = "squ_673d73dfe163cac7f29fb874b88e84de4ddd74a7"

CSV_FILE = os.path.join(BASE_PATH, "dataset_pcd_final.csv")



os.environ["SONAR_SCANNER_OPTS"] = "-Xmx4096m"

METRICS = "bugs,complexity,reliability_rating,code_smells,duplicated_lines_density,security_rating,ncloc,vulnerabilities,sqale_index,sqale_debt_ratio"

DATES_CIBLES = [(datetime.now() - timedelta(days=30*i)).strftime('%Y-%m-%d') for i in range(24)]



def get_processed_keys():

    """Charge les analyses déjà terminées pour permettre la reprise."""

    processed = set()

    if os.path.exists(CSV_FILE):

        with open(CSV_FILE, 'r', encoding='utf-8') as f:

            reader = csv.DictReader(f)

            for row in reader:

                # On crée une clé unique (nom_projet, mois)

                month_key = row['date_point'][:7]

                processed.add((row['repo'], month_key))

    return processed



def save_result(repo, date_pt, commit, data):

    file_exists = os.path.isfile(CSV_FILE)

    with open(CSV_FILE, 'a', newline='', encoding='utf-8') as f:

        writer = csv.writer(f)

        if not file_exists:

            writer.writerow(["repo", "date_point", "hash"] + METRICS.split(','))

       

        try:

            measures = {m['metric']: m['value'] for m in data['component']['measures']}

            row = [repo, date_pt, commit] + [measures.get(m, 0) for m in METRICS.split(',')]

            writer.writerow(row)

            f.flush()

        except Exception as e:

            print(f"      [!] Erreur CSV : {e}")



def run_pcd_analysis():

    print(f"--- DÉMARRAGE (MODE REPRISE ACTIVÉ) ---")

   

    # 1. Charger l'historique pour ne pas refaire le travail

    already_done = get_processed_keys()

    print(f"Info : {len(already_done)} points d'analyse déjà trouvés dans le CSV.")



    projects = [d for d in os.listdir(BASE_PATH) if os.path.isdir(os.path.join(BASE_PATH, d))]

   

    for repo in projects:

        repo_path = os.path.join(BASE_PATH, repo)

        if not os.path.exists(os.path.join(repo_path, ".git")): continue



        print(f"\n>>> PROJET : {repo.upper()}")

        os.chdir(repo_path)

        p_key = f"PCD_{repo.replace(' ', '_')}"



        for target_date in DATES_CIBLES:

            month_label = target_date[:7]

           

            # --- TEST DE REPRISE ---

            if (repo, month_label) in already_done:

                print(f"  [#] {month_label} : Déjà analysé. Skip.")

                continue



            # Trouver commit

            git_cmd = ["git", "rev-list", "-n", "1", f"--before={target_date}", "HEAD"]

            commit = subprocess.run(git_cmd, capture_output=True, text=True).stdout.strip()

           

            if not commit: continue



            print(f"  [>] {month_label} : Analyse en cours...")

            subprocess.run(["git", "checkout", "-f", commit], capture_output=True)

            subprocess.run(["git", "clean", "-fdx"], capture_output=True)

           

            work_dir = os.path.join(repo_path, ".scannerwork")

            if os.path.exists(work_dir): shutil.rmtree(work_dir, ignore_errors=True)



            # Scan

            scan_cmd = [

                SONAR_SCANNER_BIN, f"-Dsonar.host.url={SONAR_URL}", f"-Dsonar.token={SONAR_TOKEN}",

                f"-Dsonar.projectKey={p_key}", "-Dsonar.sources=.", "-Dsonar.java.binaries=.",

                "-Dsonar.scm.disabled=true", f"-Dsonar.working.directory={work_dir}", "-Dsonar.loglevel=ERROR"

            ]

           

            result = subprocess.run(scan_cmd, shell=True, capture_output=True, text=True)



            if result.returncode != 0:

                print(f"      [!] Erreur scanner. Passage au mois suivant.")

                continue



            # API extraction

            api_url = f"{SONAR_URL}/api/measures/component?component={p_key}&metricKeys={METRICS}"

            success = False

            for _ in range(6):

                time.sleep(10)

                try:

                    res = requests.get(api_url, auth=(SONAR_TOKEN, ""), timeout=15)

                    if res.status_code == 200:

                        save_result(repo, target_date, commit, res.json())

                        print(f"      [OK] Enregistré.")

                        success = True

                        break

                except: continue

           

        # Fin du projet : retour sur la branche principale (main ou master)

        subprocess.run(["git", "checkout", "-f", "main"], capture_output=True)

        subprocess.run(["git", "checkout", "-f", "master"], capture_output=True)



    print("\n--- TERMINE ---")



if __name__ == "__main__":

    run_pcd_analysis()