import streamlit as st
import pandas as pd
from datetime import date
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

st.set_page_config(page_title="Correcteur Amortissement", layout="wide")


class RemoteServiceError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def supabase_request(path, method="GET", token=None, payload=None):
    supabase_url = os.environ["SUPABASE_URL"].rstrip("/")
    headers = {
        "apikey": os.environ["SUPABASE_ANON_KEY"],
        "Content-Type": "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        f"{supabase_url}{path}",
        data=body,
        headers=headers,
        method=method,
    )
    try:
        with urlopen(request, timeout=15) as response:
            response_body = response.read()
    except HTTPError as error:
        try:
            detail = json.loads(error.read()).get("msg") or "Request rejected"
        except (json.JSONDecodeError, AttributeError):
            detail = "Request rejected"
        raise RemoteServiceError(detail, error.code) from error
    except URLError as error:
        raise RemoteServiceError(f"Unable to reach Supabase: {error.reason}") from error
    try:
        return json.loads(response_body) if response_body else {}
    except json.JSONDecodeError as error:
        raise RemoteServiceError("Supabase returned an invalid response") from error


def billing_request(path, access_token):
    billing_host = os.environ["BILLING_API_URL"].rstrip("/")
    if not billing_host.startswith(("https://", "http://")):
        billing_host = f"https://{billing_host}"
    request = Request(
        f"{billing_host}{path}",
        data=b"{}",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=20) as response:
            body = response.read()
    except HTTPError as error:
        try:
            detail = json.loads(error.read()).get("error") or "Request rejected"
        except (json.JSONDecodeError, AttributeError):
            detail = "Request rejected"
        raise RemoteServiceError(detail, error.code) from error
    except URLError as error:
        raise RemoteServiceError(f"Unable to reach billing service: {error.reason}") from error
    try:
        return json.loads(body)
    except json.JSONDecodeError as error:
        raise RemoteServiceError("Billing service returned an invalid response") from error


def save_auth_session(session):
    st.session_state["auth_session"] = {
        "access_token": session["access_token"],
        "refresh_token": session["refresh_token"],
        "user": session["user"],
    }


def refresh_auth_session(session):
    refreshed = supabase_request(
        "/auth/v1/token?grant_type=refresh_token",
        method="POST",
        payload={"refresh_token": session["refresh_token"]},
    )
    save_auth_session(refreshed)
    return refreshed


def subscription_for(session):
    user_id = quote(session["user"]["id"], safe="")
    path = f"/rest/v1/subscriptions?select=subscription_status&user_id=eq.{user_id}"
    try:
        return supabase_request(path, token=session["access_token"])
    except RemoteServiceError as error:
        if error.status != 401:
            raise
        try:
            refreshed = refresh_auth_session(session)
        except RemoteServiceError as refresh_error:
            if refresh_error.status in (400, 401):
                st.session_state.pop("auth_session", None)
                st.rerun()
            raise
        return supabase_request(path, token=refreshed["access_token"])


st.title("📉 Correcteur d'Amortissement - Tous les exercices")
st.write("Entre les chiffres de N'IMPORTE QUEL exercice, l'app corrige toute seule en Linéaire ou Dégressif.")

required_settings = ("SUPABASE_URL", "SUPABASE_ANON_KEY", "BILLING_API_URL")
missing_settings = [name for name in required_settings if not os.environ.get(name)]
if missing_settings:
    st.error("Configuration nécessaire avant utilisation : " + ", ".join(missing_settings))
    st.stop()

session = st.session_state.get("auth_session")
if session:
    st.sidebar.caption(f"Connecté : {session['user'].get('email', '')}")
    if st.sidebar.button("Se déconnecter"):
        del st.session_state["auth_session"]
        st.rerun()

if not session:
    st.markdown("### Accès client")
    login_tab, signup_tab = st.tabs(["Connexion", "Créer un compte"])
    with login_tab:
        with st.form("login_form"):
            login_email = st.text_input("Adresse e-mail")
            login_password = st.text_input("Mot de passe", type="password")
            login_submitted = st.form_submit_button("Se connecter")
        if login_submitted:
            try:
                auth = supabase_request(
                    "/auth/v1/token?grant_type=password",
                    method="POST",
                    payload={"email": login_email, "password": login_password},
                )
                save_auth_session(auth)
                st.rerun()
            except RemoteServiceError as error:
                st.error(str(error))
    with signup_tab:
        with st.form("signup_form"):
            signup_email = st.text_input("Adresse e-mail", key="signup_email")
            signup_password = st.text_input("Mot de passe (8 caractères minimum)", type="password", key="signup_password")
            signup_submitted = st.form_submit_button("Créer mon compte")
        if signup_submitted:
            if len(signup_password) < 8:
                st.error("Le mot de passe doit contenir au moins 8 caractères.")
            else:
                try:
                    result = supabase_request(
                        "/auth/v1/signup",
                        method="POST",
                        payload={"email": signup_email, "password": signup_password},
                    )
                    if result.get("access_token") and result.get("user"):
                        save_auth_session(result)
                        st.rerun()
                    st.success("Compte créé. Confirme ton adresse e-mail, puis connecte-toi.")
                except RemoteServiceError as error:
                    st.error(str(error))
    st.stop()

try:
    subscription_rows = subscription_for(session)
    session = st.session_state["auth_session"]
except RemoteServiceError as error:
    st.error(f"Impossible de vérifier l'abonnement : {error}")
    st.stop()

subscription_status = (
    subscription_rows[0].get("subscription_status")
    if subscription_rows
    else "inactive"
)
if subscription_status not in ("active", "trialing"):
    st.markdown("### Abonnement requis")
    st.write("L'accès au correcteur est réservé aux abonnés actifs.")
    st.caption("Le tarif et la périodicité seront affichés par Stripe avant la confirmation du paiement.")
    query_params = st.query_params
    if query_params.get("subscription") == "success":
        st.info("Paiement reçu. La confirmation peut prendre quelques secondes ; actualise le statut ci-dessous.")
    elif query_params.get("subscription") == "cancelled":
        st.info("Paiement annulé ; aucun abonnement n'a été activé.")
    if st.button("S'abonner"):
        try:
            checkout = billing_request("/checkout", session["access_token"])
            st.link_button("Continuer vers le paiement sécurisé", checkout["url"], type="primary")
        except (RemoteServiceError, KeyError) as error:
            st.error(f"Impossible de démarrer le paiement : {error}")
    if st.button("Actualiser le statut de paiement"):
        st.rerun()
    st.stop()

if st.sidebar.button("Gérer / annuler mon abonnement"):
    try:
        portal = billing_request("/portal", session["access_token"])
        st.sidebar.link_button("Ouvrir le portail de facturation", portal["url"])
    except (RemoteServiceError, KeyError) as error:
        st.sidebar.error(f"Portail indisponible : {error}")

st.caption("Outil pédagogique de calcul : vérifie les règles comptables et fiscales applicables à ton pays.")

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

