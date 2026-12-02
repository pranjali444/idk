# WattWise
Streamlit app that forecasts a home electricity bill and warns before a slab is crossed.

## Run on your laptop
    pip install -r requirements.txt
    streamlit run app.py

## Host on Streamlit Community Cloud
1. Create a public GitHub repository and upload app.py, logic.py, requirements.txt and README.md.
2. Sign in at https://share.streamlit.io with GitHub.
3. Click "Create app", pick the repository and branch, set the main file to app.py, then Deploy.

## Data
Nothing is stored on the server. Use "Save as CSV" before closing and "Load file" next time.

## Demo values (made up, for the presentation)
Readings: 1 Nov 5000, 6 Nov 5042, 11 Nov 5081, 16 Nov 5125
Appliances (name, watts, quantity, hours): AC 1500,1,2 | Fridge 100,1,24 | Fan 70,3,8 | TV 100,1,4
