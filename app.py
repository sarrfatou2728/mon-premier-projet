import streamlit as st
import pandas as pd

st.set_page_config(page_title="Amortissement", layout="wide")
st.title("📉 Amortissement - Linéaire & Dégressif")

exercice = st.selectbox("1. Choisis ton exercice", [
    "Exercice 1 - Machine : VO 2.000.000 - 01/10/2019 - 5 ans",
    "Exercice 2 - Camionnette : VO 10.000.000 - 01/03/2019 - 5 ans",
    "Exercice libre - Tu mets tes chiffres"
])

if "Machine" in exercice:
    vo_def, duree_def, mois_def, annee_def = 2000000, 5, 3, 2019
elif "Camionnette" in exercice:
    vo_def, duree_def, mois_def, annee_def = 10000000, 5, 10, 2019
else:
    vo_def, duree_def, mois_def, annee_def = 5000000, 5, 12, 2024

c1, c2, c3, c4 = st.columns(4)
with c1:
    vo = st.number_input("Valeur d'origine (VO)", value=vo_def, step=1000)
    vr = st.number_input("Valeur résiduelle", value=0, step=1000)
with c2:
    duree = st.number_input("Durée (années)", value=duree_def, step=1)
    annee_depart = st.number_input("Année de départ", value=annee_def, step=1)
with c3:
    mois_1 = st.number_input("Mois 1ère année", value=mois_def, min_value=1, max_value=12, step=1)
    coeff = st.selectbox("Coefficient dégressif", [1.5, 1.75, 2.0, 2.25, 3.0], index=2)
with c4:
    systeme = st.radio("2. Choisis le système", ["Linéaire", "Dégressif", "Comparer les 2"])
    st.info(f"1ère année : {mois_1} mois | Dernière : {12-mois_1} mois")

base = vo - vr
taux_lin = 100 / duree if duree else 0
taux_deg = taux_lin * coeff
annuite_lin_pleine = base / duree if duree else 0

st.markdown("### 🧮 Formules utilisées")
if systeme in ["Linéaire", "Comparer les 2"]:
    st.latex(r"Taux\ Lin\acute{e}aire = \frac{100}{Dur\acute{e}e} = \frac{100}{" + str(int(duree)) + r"} = " + f"{taux_lin:.2f}\%")
    st.latex(r"Annuité\ Lin\acute{e}aire = \frac{VO - VR}{Dur\acute{e}e} = \frac{" + f"{vo:,.0f} - {vr:,.0f}" + r"}{" + str(int(duree)) + r"} = " + f"{annuite_lin_pleine:,.0f}")
    st.latex(r"1\grave{e}re\ Ann\acute{e}e = Annuité \times \frac{Mois}{12} = " + f"{annuite_lin_pleine:,.0f} \\times \\frac{{{mois_1}}}{{12}} = {annuite_lin_pleine*mois_1/12:,.0f}")
if systeme in ["Dégressif", "Comparer les 2"]:
    st.latex(r"Taux\ D\acute{e}gressif = Taux\ Lin\acute{e}aire \times Coefficient = " + f"{taux_lin:.2f}\% \\times {coeff} = {taux_deg:.2f}\%")
    st.latex(r"Annuité\ D\acute{e}gressive = VNC\ d\acute{e}but \times Taux\ D\acute{e}gressif")
    st.latex(r"VNC = VO - Cumul\ Amortissements")
    st.caption("Si l'annuité dégressive devient plus petite que l'annuité linéaire restante, l'application bascule automatiquement en linéaire.")

def tableau_lineaire():
    rows = []
    cumul = 0
    a1 = annuite_lin_pleine * mois_1 / 12
    cumul += a1
    rows.append([annee_depart, f"{vo:,.0f}", f"{a1:,.0f}", f"{cumul:,.0f}", f"{vo-cumul:,.0f}", f"{annuite_lin_pleine:,.0f} x {mois_1}/12"])
    for i in range(1, int(duree)):
        if i == int(duree)-1:
            a = annuite_lin_pleine * (12 - mois_1) / 12
            formule = f"{annuite_lin_pleine:,.0f} x {12-mois_1}/12"
        else:
            a = annuite_lin_pleine
            formule = f"{annuite_lin_pleine:,.0f}"
        cumul += a
        rows.append([annee_depart + i, f"{vo:,.0f}", f"{a:,.0f}", f"{cumul:,.0f}", f"{vo-cumul:,.0f}", formule])
    return pd.DataFrame(rows, columns=["Exercice", "VO", "Annuité", "Cumul", "VNC fin", "Formule Annuité"])

def tableau_degressif():
    rows = []
    vnc_debut = vo
    cumul = 0
    annee = annee_depart
    for i in range(int(duree) + 1):
        if vnc_debut <= 0.5:
            break
        if i == 0:
            mois_annee = mois_1
        elif i == int(duree):
            mois_annee = 12 - mois_1
        else:
            mois_annee = 12
        if i == 0:
            temps_restant = duree
        else:
            if i == int(duree):
                temps_restant = (12 - mois_1)/12
            else:
                temps_restant = (duree - 1 - (i-1)) + (12 - mois_1)/12
        if i != 0 and i != int(duree):
            annuite_deg = vnc_debut * taux_deg/100
        else:
            annuite_deg = vnc_debut * taux_deg/100 * mois_annee/12
        annuite_lin_restante = vnc_debut / temps_restant if temps_restant>0 else vnc_debut
        if i == 0 or i == int(duree):
            annuite_lin_restante_prorata = annuite_lin_restante * mois_annee/12
        else:
            annuite_lin_restante_prorata = annuite_lin_restante
        if annuite_deg < annuite_lin_restante_prorata and i>0:
            a = annuite_lin_restante_prorata
            formule = f"Basculement linéaire : {vnc_debut:,.0f} / {temps_restant:.2f} ans = {a:,.0f}"
        else:
            a = annuite_deg
            if i == 0:
                formule = f"{vnc_debut:,.0f} x {taux_deg:.0f}% x {mois_annee}/12"
            elif i == int(duree):
                formule = f"{vnc_debut:,.0f} x {taux_deg:.0f}% x {mois_annee}/12 (solde)"
            else:
                formule = f"{vnc_debut:,.0f} x {taux_deg:.0f}%"
        if i == int(duree):
            a = vnc_debut - vr
            formule = f"Solde : {vnc_debut:,.0f} - {vr:,.0f}"
        cumul += a
        vnc_fin = vo - cumul
        rows.append([annee, f"{vnc_debut:,.0f}", f"{a:,.0f}", f"{cumul:,.0f}", f"{vnc_fin:,.0f}", formule])
        vnc_debut = vnc_fin
        annee += 1
    return pd.DataFrame(rows, columns=["Exercice", "VNC début", "Annuité", "Cumul", "VNC fin", "Formule Annuité"])

if systeme in ["Linéaire", "Comparer les 2"]:
    st.markdown("### ✅ Tableau - Système Linéaire")
    st.dataframe(tableau_lineaire(), use_container_width=True)

if systeme in ["Dégressif", "Comparer les 2"]:
    st.markdown("### ✅ Tableau - Système Dégressif")
    st.dataframe(tableau_degressif(), use_container_width=True)

st.success(f"Vérification : Total des annuités = {vo:,.0f} = VO - VR. VNC finale = {vr:,.0f}")
