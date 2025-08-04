import streamlit as st
import sqlite3
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.select import Select

import time
import os
import requests
from dotenv import load_dotenv 


load_dotenv()
API_KEY = os.getenv('NOCAPTCHA_API_KEY')

conn = sqlite3.connect('queries.db', check_same_thread=False)
c = conn.cursor()
c.execute('''CREATE TABLE IF NOT EXISTS queries 
             (id INTEGER PRIMARY KEY, case_type TEXT, case_number TEXT, year TEXT, response TEXT)''')
conn.commit()


def scrape_case(case_type, case_number, year):
    try:
        options = Options()
        options.headless = True  
        driver = webdriver.Chrome(options=options)
        
        driver.get('https://delhihighcourt.nic.in/app/get-case-type-status')
        wait = WebDriverWait(driver, 15)  
        
        case_type_elem = wait.until(EC.presence_of_element_located((By.ID, 'ddlCaseType')))
        case_type_select = Select(case_type_elem)
        case_type_select.select_by_visible_text(case_type)  
        print(f"Selected Case Type: {case_type}")
        
        case_number_input = wait.until(EC.presence_of_element_located((By.ID, 'txtCaseNo')))
        case_number_input.send_keys(case_number)
        print(f"Entered Case Number: {case_number}")
        
        year_elem = wait.until(EC.presence_of_element_located((By.ID, 'ddlYear')))
        year_select = Select(year_elem)
        year_select.select_by_visible_text(year)  
        print(f"Selected Year: {year}")
        
        st.warning("Numeric CAPTCHA detected. Solving automatically via NoCaptcha AI...")
        
        captcha_img = wait.until(EC.presence_of_element_located((By.ID, 'imgCaptcha')))
        captcha_url = captcha_img.get_attribute('src')
        captcha_image_response = requests.get(captcha_url)
        captcha_image = captcha_image_response.content 
        
        api_url = "https://api.nocaptcha.ai/solve"
        payload = {
            "type": "normal",  
            "key": API_KEY,
            "image": captcha_image,  
            "numeric": True 
        }
        response = requests.post(api_url, json=payload)
        result = response.json()
        
        if result.get('status') == 'ready':
            captcha_solution = result['solution']
            captcha_input = wait.until(EC.presence_of_element_located((By.ID, 'txtCaptcha')))
            captcha_input.send_keys(captcha_solution)
            print(f"Entered CAPTCHA: {captcha_solution}")
            time.sleep(2) 
        else:
            raise Exception("CAPTCHA solving failed: " + result.get('error', 'Unknown error'))
        
        submit_button = wait.until(EC.element_to_be_clickable((By.ID, 'btnSubmit')))
        submit_button.click()
        time.sleep(5)  
        print("Form submitted, waiting for results...")
        
        soup = BeautifulSoup(driver.page_source, 'html.parser')
        
        try:
            result_table = soup.find('table', id='gvCaseList')
            if result_table:
                rows = result_table.find_all('tr')[1:]  
                if rows:
                    first_row = rows[0]
                    cols = first_row.find_all('td')
                    parties = cols[2].text.strip() if len(cols) > 2 else 'N/A'  
                    filing_date = 'N/A'   
                    next_hearing = cols[3].text.strip() if len(cols) > 3 else 'N/A'  
                    pdf_link = cols[4].find('a')['href'] if len(cols) > 4 and cols[4].find('a') else None
                else:
                    parties = filing_date = next_hearing = 'N/A'
                    pdf_link = None
            else:
                parties = filing_date = next_hearing = 'N/A'
                pdf_link = None
        except:
            parties = filing_date = next_hearing = 'N/A'
            pdf_link = None
        
        driver.quit()
        
        raw_response = str(soup)
        c.execute("INSERT INTO queries (case_type, case_number, year, response) VALUES (?, ?, ?, ?)",
                  (case_type, case_number, year, raw_response))
        conn.commit()
        
        return {
            'parties': parties,
            'filing_date': filing_date,
            'next_hearing': next_hearing,
            'pdf_link': pdf_link
        }
    except Exception as e:
        try:
            driver.quit()
        except:
            pass
        return {'error': str(e)}





# Streamlit UI
st.title("Court-Data Fetcher & Mini-Dashboard")
st.markdown("Fetch case details and latest orders from Faridabad District Court.")

with st.form(key='case_form'):
    st.subheader("Enter Case Details")
    case_type = st.text_input("Case Type (e.g., Civil, Criminal)", value="")
    case_number = st.text_input("Case Number", value="")
    year = st.text_input("Filing Year (e.g., 2023)", value="")
    submit_button = st.form_submit_button(label="Fetch Case Details")

if submit_button:
    if not case_type or not case_number or not year:
        st.error("Please fill in all fields.")
    elif not API_KEY:
        st.error("NoCaptcha AI API key not found. Set it in your .env file.")
    else:
        with st.spinner("Fetching case details... This may take a moment."):
            result = scrape_case(case_type, case_number, year)
            
            if 'error' in result:
                st.error(f"Error fetching data: {result['error']}")
            else:
                st.success("Case details fetched successfully!")
                st.subheader("Case Details")
                st.markdown(f"**Parties:** {result['parties']}")
                st.markdown(f"**Filing Date:** {result['filing_date']}")
                st.markdown(f"**Next Hearing:** {result['next_hearing']}")
                
                if result['pdf_link']:
                    st.markdown("**Download Latest Order/Judgment PDF:**")
                    st.markdown(f"Click [here]({result['pdf_link']}) to open the PDF link in your browser.")
                else:
                    st.warning("No PDF link available for the latest order.")
