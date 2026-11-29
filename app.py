import streamlit as st

st.title("Mon Appli Utile")

st.write("1. Calculateur de budget")

revenu = st.number_input("Combien tu gagnes par mois ?", min_value=0)
depense = st.number_input("Combien tu depenses par mois ?", min_value=0)

if st.button("Calculer mon reste"):
    reste = revenu - depense
    st.write("Il te reste :")
    st.write(reste)

st.write("2. Convertisseur FCFA en Euro")
montant = st.number_input("Montant en FCFA", min_value=0)
if st.button("Convertir"):
    st.write(montant / 655.96)
    st.write("euros")
