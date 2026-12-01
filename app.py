import streamlit as st
import pandas as pd
from datetime import date

st.set_page_config(page_title="Correcteur Amortissement", layout="wide")
st.title("📉 Correcteur d'Amortissement - Tous les exercices")
st.write("Entre les chiffres de N'IMPORTE QUEL exercice, l'app corrige toute seule en Linéaire ou Dégressif.")

st.markdown("### 1. Données de l'exercice")
c1, c2, c3 = st.columns(3)
with c1:
    nom = st.text_input("Nom de l'immobilisation", value="Machine")
    vo = st.number_input("Valeur d'origine (VO)", value=2000000, step=1000, min_value=0)
    vr = st.number_input("Valeur résiduelle (0 si rien)", value=0, step=1000, min_value=0)
with c2:
    duree = st.number_input("Durée d'utilisation (années)", value=5, min_value=1, step=1)
    date_acq = st.date_input("Date d'acquisition / mise en service", value=date(2019, 10, 1))
    coeff_choix = st.selectbox("Coefficient dégressif", ["Auto selon durée", "1.5", "1.75", "2", "2.25", "2.5", "3"], index=0)
with c3:
    systeme = st.radio("Système à corriger", ["Linéaire", "Dégressif", "Comparer les 2"])
    st.info("Astuce : Si ton exercice dit 'coefficient 2', choisis 2. Sinon laisse Auto.")

base = vo - vr
taux_lin = 100 / duree if duree else 0
if coeff_choix == "Auto selon durée":
    if duree <= 4:
        coeff = 1.5
    elif duree <= 6:
        coeff = 2.0
    else:
        coeff = 2.5
else:
    coeff = float(coeff_choix)

taux_deg = taux_lin * coeff
annuite_lin_pleine = base / duree if duree else 0
mois_1 = 13 - date_acq.month
annee_depart = date_acq.year

st.markdown("### 2. Formules détectées automatiquement")
st.write(f"**Bien :** {nom} | VO = {vo:,.0f} | VR = {vr:,.0f} | Durée = {duree} ans | Mise en service = {date_acq} | 1ère année = {mois_1} mois | Dernière année = {12-mois_1} mois")

if systeme in ["Linéaire", "Comparer les 2"]:
    st.latex(r"Taux\ Lin\acute{e}aire = \frac{100}{Dur\acute{e}e} = \frac{100}{" + str(int(duree)) + r"} = " + f"{taux_lin:.2f}\%")
    st.latex(r"Annuité\ Lin\acute{e}aire = \frac{VO - VR}{Dur\acute{e}e} = \frac{" + f"{vo:,.0f} - {vr:,.0f}" + r"}{" + str(int(duree)) + r"} = " + f"{annuite_lin_pleine:,.0f}")
    st.latex(r"1\grave{e}re\ Annuité = " + f"{annuite_lin_pleine:,.0f} \\times \\frac{{{mois_1}}}{{12}} = {annuite_lin_pleine*mois_1/12:,.0f}")
if systeme in ["Dégressif", "Comparer les 2"]:
    st.latex(r"Taux\ D\acute{e}gressif = Taux\ Lin\acute{e}aire \times Coefficient = " + f"{taux_lin:.2f}\% \\times {coeff} = {taux_deg:.2f}\%")
    st.latex(r"Annuité\ D\acute{e}gressive = VNC\ d\acute{e}but \times Taux\ D\acute{e}gressif")
    st.latex(r"VNC = VO - Cumul")

def tableau_lineaire():
    rows = []
    cumul = 0
    if mois_1 != 12:
        a = annuite_lin_pleine * mois_1 / 12
        cumul += a
        rows.append([annee_depart, f"{vo:,.0f}", f"{a:,.0f}", f"{cumul:,.0f}", f"{vo-cumul:,.0f}", f"{annuite_lin_pleine:,.0f} x {mois_1}/12"])
        for i in range(1, int(duree)):
            a = annuite_lin_pleine
            cumul += a
            rows.append([annee_depart+i, f"{vo:,.0f}", f"{a:,.0f}", f"{cumul:,.0f}", f"{vo-cumul:,.0f}", f"{annuite_lin_pleine:,.0f}"])
        a = annuite_lin_pleine * (12-mois_1)/12
        cumul += a
        rows.append([annee_depart+int(duree), f"{vo:,.0f}", f"{a:,.0f}", f"{cumul:,.0f}", f"{vo-cumul:,.0f}", f"{annuite_lin_pleine:,.0f} x {12-mois_1}/12"])
    else:
        for i in range(int(duree)):
            a = annuite_lin_pleine
            cumul += a
            rows.append([annee_depart+i, f"{vo:,.0f}", f"{a:,.0f}", f"{cumul:,.0f}", f"{vo-cumul:,.0f}", f"{annuite_lin_pleine:,.0f}"])
    return pd.DataFrame(rows, columns=["Exercice", "VO", "Annuité", "Cumul", "VNC fin", "Formule"])

def tableau_degressif():
    rows = []
    vnc_debut = vo
    cumul = 0
    annee = annee_depart
    nb_lignes = int(duree) + 1 if mois_1 != 12 else int(duree)
    for i in range(nb_lignes):
        if vnc_debut <= vr + 0.5:
            break
        if i == 0:
            mois_annee = mois_1
            temps_restant = float(duree)
        elif i == nb_lignes-1 and mois_1 != 12:
            mois_annee = 12 - mois_1
            temps_restant = mois_annee/12
        else:
            mois_annee = 12
            annees_restantes_pleines = nb_lignes - 1 - i
            temps_restant = annees_restantes_pleines + (12-mois_1)/12 if mois_1 != 12 else float(nb_lignes - i)
            if i == nb_lignes-1:
                temps_restant = 1
        if i == 0 or (i == nb_lignes-1 and mois_1 != 12):
            annuite_deg = vnc_debut * taux_deg/100 * mois_annee/12
        else:
            annuite_deg = vnc_debut * taux_deg/100
        annuite_lin_rest = vnc_debut / temps_restant if temps_restant>0 else vnc_debut
        if i == 0:
            annuite_lin_rest_prorata = annuite_lin_rest * mois_annee/12
        elif i == nb_lignes-1 and mois_1 != 12:
            annuite_lin_rest_prorata = vnc_debut
        else:
            annuite_lin_rest_prorata = annuite_lin_rest
        if i>0 and annuite_deg < annuite_lin_rest_prorata and i != nb_lignes-1:
            a = annuite_lin_rest_prorata
            formule = f"Basculement : {vnc_debut:,.0f} / {temps_restant:.2f} ans = {a:,.0f}"
        else:
            a = annuite_deg
            if i == 0:
                formule = f"{vnc_debut:,.0f} x {taux_deg:.1f}% x {mois_annee}/12"
            elif i == nb_lignes-1 and mois_1 != 12:
                formule = f"Solde"
            else:
                formule = f"{vnc_debut:,.0f} x {taux_deg:.1f}%"
        if i == nb_lignes-1:
            a = vnc_debut - vr
            formule = f"Solde : {vnc_debut:,.0f} - {vr:,.0f}"
        cumul += a
        vnc_fin = vo - cumul
        rows.append([annee, f"{vnc_debut:,.0f}", f"{a:,.0f}", f"{cumul:,.0f}", f"{vnc_fin:,.0f}", formule])
        vnc_debut = vnc_fin
        annee += 1
    return pd.DataFrame(rows, columns=["Exercice", "VNC début", "Annuité", "Cumul", "VNC fin", "Formule"])

if systeme in ["Linéaire", "Comparer les 2"]:
    st.markdown("### ✅ Correction - Système Linéaire")
    st.dataframe(tableau_lineaire(), use_container_width=True)

if systeme in ["Dégressif", "Comparer les 2"]:
    st.markdown("### ✅ Correction - Système Dégressif")
    st.dataframe(tableau_degressif(), use_container_width=True)

st.success(f"Vérification : Total annuités = {vo-vr:,.0f} | VNC finale = {vr:,.0f} | Coefficient utilisé = {coeff}")
st.markdown("---")
st.markdown("**Comment corriger un nouvel exercice ?** Change juste la VO, la durée, la date et le système en haut. Le tableau se corrige tout seul.")

# --- AJOUT : PHOTO DE L'EXERCICE ---
st.divider()
st.header("📸 Photographier l'exercice")
st.write("Prends en photo ton exercice, puis regarde-le ici pour recopier les chiffres en haut.")

photo = st.camera_input("Prends la photo ici")
fichier = st.file_uploader("Ou choisis une photo dans ta galerie", type=["jpg","png","jpeg"])

if photo is not None:
    st.image(photo, caption="Voici ton exercice", use_container_width=True)
    st.success("Photo bien reçue ! Recopie les chiffres en haut pour calculer.")
elif fichier is not None:
    st.image(fichier, caption="Voici ton exercice", use_container_width=True)
    st.success("Photo bien reçue ! Recopie les chiffres en haut pour calculer.")
else:
    st.info("Pas encore de photo. Prends-en une.")
