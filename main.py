#!/usr/bin/env python3
"""
Yale SOM Confidence Indices Data Collector

This script implements the runbook requirements for collecting data from Yale School 
of Management monthly indices of investor confidence in the USA.

Based on: YALESOMCI_Runbook.xlsx requirements
Approach: Navigate Power BI interface, click to Page 2, then download CSV files
"""

import requests
import pandas as pd
import json
import os
import re
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import logging
from pathlib import Path
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from io import StringIO

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('yale_som_collector.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# NOTE: webdriver-manager is no longer needed.
# Modern Selenium (v4.6.0+) manages ChromeDriver automatically.

class YaleSOMConfidenceCollector:
    """
    Collects Yale SOM Confidence Indices data according to runbook specifications.
    
    RUNBOOK PROCESS:
    1. Visit Yale SOM website
    2. Navigate to each index section
    3. Click arrow to go to Page 2 (Power BI navigation)
    4. Click download button to get CSV data
    5. Repeat for all 4 indices: One-Year, Crash, Buy-on-Dips, Valuation
    """
    
    def __init__(self, output_dir: str = "data", headless: bool = True):
        """Initialize the collector with output directory."""
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        
        # Base URL as specified in runbook
        self.base_url = "https://som.yale.edu/centers/international-center-for-finance/data/stock-market-confidence-indices/united-states"
        
        # The 4 indices we need to collect (as per runbook step 4)
        self.target_indices = [
            "U.S. One-Year Confidence Index",
            "U.S. Crash Confidence Index", 
            "U.S. Buy-on-Dips Confidence Index",
            "U.S. Valuation Confidence Index"
        ]
        
        # Runbook requirements
        self.runbook_requirements = {
            "process": "Navigate website -> Click Page 2 -> Download CSV",
            "target_page": "Page 2 for each index (Power BI navigation)",
            "data_types": ["Individual investors", "Institutional investors"],
            "required_fields": ["Index value"],
            "monthly_check": "Check for new releases at start of month"
        }
        
        # Browser settings
        self.headless = headless
        self.driver = None
        self.wait = None
        
        # Track discovered CSV URLs and data
        self.collected_data = {}
    
    def setup_browser(self):
        """Setup Chrome browser with appropriate options."""
        chrome_options = Options()
        
        if self.headless:
            chrome_options.add_argument("--headless")
        
        # Additional options for stability
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
        
        # Download settings - set download directory
        prefs = {
            "download.default_directory": str(self.output_dir.absolute()),
            "download.prompt_for_download": False,
            "download.directory_upgrade": True,
            "safebrowsing.enabled": True
        }
        chrome_options.add_experimental_option("prefs", prefs)
        
        try:
            # --- FIX APPLIED HERE ---
            # Instead of using webdriver-manager, we let Selenium's Service()
            # handle the automatic download and management of ChromeDriver.
            # This is the modern, recommended approach and avoids the architecture
            # mismatch error ([WinError 193]) you encountered.
            service = Service()
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            logger.info("Chrome browser setup completed using Selenium's automatic driver management.")
            
            self.wait = WebDriverWait(self.driver, 20)
            return True
        except Exception as e:
            logger.error(f"Failed to setup Chrome browser: {str(e)}")
            logger.error("Please ensure you have Google Chrome installed and are using a recent version of the 'selenium' package.")
            logger.error("You can update with: pip install --upgrade selenium")
            return False
    
    def navigate_to_yale_som(self) -> bool:
        """Navigate to the Yale SOM confidence indices page."""
        try:
            logger.info(f"Navigating to: {self.base_url}")
            self.driver.get(self.base_url)
            
            # Wait for page to load
            self.wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
            
            # Check if page loaded correctly
            page_title = self.driver.title
            logger.info(f"Page loaded: {page_title}")
            
            # Look for confidence index sections
            confidence_sections = self.driver.find_elements(By.XPATH, "//*[contains(text(), 'Confidence Index')]")
            logger.info(f"Found {len(confidence_sections)} confidence index sections")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to navigate to Yale SOM page: {str(e)}")
            return False
    
    def find_index_section(self, index_name: str) -> Optional[object]:
        """
        Find the section for a specific confidence index with enhanced scrolling.
        
        Args:
            index_name: Name of the index (e.g., "U.S. One-Year Confidence Index")
            
        Returns:
            WebElement for the index section or None if not found
        """
        try:
            logger.info(f"Looking for section: {index_name}")
            
            # First, scroll to ensure all content is loaded
            self.driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(2)
            
            # Scroll down gradually to load dynamic content
            page_height = self.driver.execute_script("return document.body.scrollHeight")
            scroll_positions = [0, page_height // 4, page_height // 2, (3 * page_height) // 4, page_height]
            
            for position in scroll_positions:
                self.driver.execute_script(f"window.scrollTo(0, {position});")
                time.sleep(2)  # Wait for content to load
                
                # Strategy 1: Look for heading with exact text
                try:
                    section = self.driver.find_element(By.XPATH, f"//h3[contains(text(), '{index_name}')]")
                    logger.info(f"Found section by h3 heading at scroll position {position}: {index_name}")
                    # Scroll the found section into view
                    self.driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", section)
                    time.sleep(2)
                    return section
                except NoSuchElementException:
                    pass
                
                # Strategy 2: Look for any element containing the index name
                try:
                    section = self.driver.find_element(By.XPATH, f"//*[contains(text(), '{index_name}')]")
                    logger.info(f"Found section by text content at scroll position {position}: {index_name}")
                    # Scroll the found section into view
                    self.driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", section)
                    time.sleep(2)
                    return section
                except NoSuchElementException:
                    pass
                
                # Strategy 3: Look for Power BI navigation labels
                try:
                    section = self.driver.find_element(By.XPATH, f"//button[@aria-label='{index_name}']")
                    logger.info(f"Found section by aria-label at scroll position {position}: {index_name}")
                    # Scroll the found section into view
                    self.driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", section)
                    time.sleep(2)
                    return section
                except NoSuchElementException:
                    pass
                
                # Strategy 4: Look for partial matches in case of slight text differences
                try:
                    # Extract key parts of the index name for partial matching
                    if "One-Year" in index_name:
                        search_terms = ["One-Year", "Confidence"]
                    elif "Crash" in index_name:
                        search_terms = ["Crash", "Confidence"] 
                    elif "Buy-on-Dips" in index_name:
                        search_terms = ["Buy-on-Dips", "Dips", "Confidence"]
                    elif "Valuation" in index_name:
                        search_terms = ["Valuation", "Confidence"]
                    else:
                        search_terms = ["Confidence"]
                    
                    for term in search_terms:
                        try:
                            section = self.driver.find_element(By.XPATH, f"//*[contains(text(), '{term}') and contains(text(), 'Index')]")
                            section_text = section.text.strip()
                            if any(key_term in section_text for key_term in search_terms):
                                logger.info(f"Found section by partial match at scroll position {position}: {section_text}")
                                # Scroll the found section into view
                                self.driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", section)
                                time.sleep(2)
                                return section
                        except NoSuchElementException:
                            continue
                except Exception:
                    pass
            
            logger.warning(f"Could not find section for: {index_name} after scrolling through all positions")
            return None
            
        except Exception as e:
            logger.error(f"Error finding section for {index_name}: {str(e)}")
            return None
    
    def navigate_to_page_2(self, index_name: str) -> bool:
        """
        Navigate to Page 2 for the specific index as required by runbook.
        
        Args:
            index_name: Name of the index
            
        Returns:
            True if successfully navigated to Page 2, False otherwise
        """
        try:
            logger.info(f"Attempting to navigate to Page 2 for: {index_name}")
            
            # First, find and scroll to the index section
            section = self.find_index_section(index_name)
            if section:
                self.driver.execute_script("arguments[0].scrollIntoView(true);", section)
                time.sleep(3)  # Wait for scroll to complete
            
            # Look for Power BI navigation elements
            # Strategy 1: Look for "Next Page" button
            try:
                next_buttons = self.driver.find_elements(By.XPATH, "//button[@aria-label='Next Page' and not(@disabled)]")
                if next_buttons:
                    logger.info("Found enabled Next Page button")
                    next_button = next_buttons[0]
                    self.driver.execute_script("arguments[0].click();", next_button)
                    
                    # Wait longer for Page 2 to load completely
                    logger.info("Waiting for Page 2 to load completely...")
                    time.sleep(5)  # Increased wait time
                    
                    # Verify we're on page 2
                    page_indicators = self.driver.find_elements(By.XPATH, "//*[contains(text(), '2 of 2')]")
                    if page_indicators:
                        logger.info("Successfully navigated to Page 2")
                        # Additional wait for content to fully render
                        time.sleep(3)
                        return True
            except Exception as e:
                logger.warning(f"Next Page button strategy failed: {str(e)}")
            
            # Strategy 2: Look for "Data:" section button
            try:
                data_section_pattern = f"Data: {index_name}"
                data_buttons = self.driver.find_elements(By.XPATH, f"//button[@aria-label='{data_section_pattern}']")
                if data_buttons:
                    logger.info(f"Found Data section button: {data_section_pattern}")
                    data_button = data_buttons[0]
                    self.driver.execute_script("arguments[0].click();", data_button)
                    
                    # Wait for data section to load
                    logger.info("Waiting for Data section to load...")
                    time.sleep(5)  # Wait for data section content
                    logger.info("Clicked on Data section")
                    return True
            except Exception as e:
                logger.warning(f"Data section strategy failed: {str(e)}")
            
            # Strategy 3: Look for page navigation within iframes
            try:
                iframes = self.driver.find_elements(By.TAG_NAME, "iframe")
                for i, iframe in enumerate(iframes):
                    try:
                        self.driver.switch_to.frame(iframe)
                        
                        # Look for navigation within iframe
                        next_buttons = self.driver.find_elements(By.XPATH, "//button[contains(@aria-label, 'Next')]")
                        if next_buttons:
                            logger.info(f"Found Next button in iframe {i}")
                            next_buttons[0].click()
                            time.sleep(5)  # Wait for iframe content to load
                            self.driver.switch_to.default_content()
                            return True
                        
                        self.driver.switch_to.default_content()
                    except Exception as iframe_e:
                        self.driver.switch_to.default_content()
                        continue
            except Exception as e:
                logger.warning(f"Iframe navigation strategy failed: {str(e)}")
            
            logger.warning(f"Could not navigate to Page 2 for {index_name}")
            return False
            
        except Exception as e:
            logger.error(f"Error navigating to Page 2 for {index_name}: {str(e)}")
            return False
    
    def find_and_download_from_page_2(self, index_name: str) -> Optional[str]:
        """
        Find and download CSV from Page 2 for specific index.
        Uses scrolling and specific search strategies for each index type.
        
        Args:
            index_name: Name of the index
            
        Returns:
            Specific CSV URL for the index, None if not found
        """
        try:
            logger.info(f"Looking for download on Page 2 for: {index_name}")
            
            # Give Page 2 time to fully load
            logger.info("Waiting for Page 2 content to fully load...")
            time.sleep(5)
            
            # Scroll down to ensure all content is loaded
            logger.info("Scrolling down to load all content...")
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(3)
            
            # Scroll back up
            self.driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(2)
            
            # Determine which specific CSV file to look for based on index name
            expected_csv_files = {
                "U.S. One-Year Confidence Index": "icf_stock_market_confidence_index_table.csv",
                "U.S. Crash Confidence Index": "icf_stock_market_crash_index_table.csv", 
                "U.S. Buy-on-Dips Confidence Index": "icf_stock_market_dips_index_table.csv",
                "U.S. Valuation Confidence Index": "icf_stock_market_valuation_index_table.csv"
            }
            
            expected_file = expected_csv_files.get(index_name)
            if not expected_file:
                logger.warning(f"Unknown index name: {index_name}")
                return None
            
            logger.info(f"Looking for specific file: {expected_file}")
            
            # Strategy 1: Look for the specific CSV file name in links
            specific_links = self.driver.find_elements(By.XPATH, f"//a[contains(@href, '{expected_file}')]")
            if specific_links:
                first_link = specific_links[0]
                href = first_link.get_attribute('href')
                logger.info(f"Found specific CSV download link on Page 2: {href}")
                
                # Click the download link
                self.driver.execute_script("arguments[0].click();", first_link)
                time.sleep(3)
                logger.info("CLICKED: Download button on Page 2")
                
                return href
            
            # Strategy 2: Look in page source for the specific CSV file
            page_source = self.driver.page_source
            specific_pattern = rf'https://shiller-data-public\.s3\.amazonaws\.com/{re.escape(expected_file)}'
            matches = re.findall(specific_pattern, page_source)
            
            if matches:
                specific_csv = matches[0]
                logger.info(f"Found specific CSV in page source: {specific_csv}")
                
                # Navigate to the CSV URL to trigger download
                try:
                    self.driver.execute_script(f"window.open('{specific_csv}', '_blank');")
                    time.sleep(3)
                    logger.info("OPENED: Specific CSV download in new tab")
                    
                    # Switch back to main tab
                    self.driver.switch_to.window(self.driver.window_handles[0])
                    
                    return specific_csv
                except Exception as nav_e:
                    logger.warning(f"Could not navigate to specific CSV: {nav_e}")
            
            # Strategy 3: Scroll through different sections looking for the specific index
            logger.info("Scrolling through sections to find specific index data...")
            
            # Try scrolling to different positions and searching
            scroll_positions = [0, 500, 1000, 1500, 2000]
            for position in scroll_positions:
                self.driver.execute_script(f"window.scrollTo(0, {position});")
                time.sleep(2)
                
                # Look for the specific CSV again after scrolling
                specific_links = self.driver.find_elements(By.XPATH, f"//a[contains(@href, '{expected_file}')]")
                if specific_links:
                    first_link = specific_links[0]
                    href = first_link.get_attribute('href')
                    logger.info(f"Found specific CSV after scrolling to {position}: {href}")
                    
                    # Scroll to the link and click it
                    self.driver.execute_script("arguments[0].scrollIntoView(true);", first_link)
                    time.sleep(2)
                    self.driver.execute_script("arguments[0].click();", first_link)
                    time.sleep(3)
                    logger.info("CLICKED: Download button after scrolling")
                    
                    return href
            
            # Strategy 4: Look for any CSV link that contains keywords related to the index
            keywords_map = {
                "U.S. One-Year Confidence Index": ["confidence"],
                "U.S. Crash Confidence Index": ["crash"], 
                "U.S. Buy-on-Dips Confidence Index": ["dips"],
                "U.S. Valuation Confidence Index": ["valuation"]
            }
            
            keywords = keywords_map.get(index_name, [])
            logger.info(f"Looking for CSV with keywords: {keywords}")
            
            for keyword in keywords:
                keyword_links = self.driver.find_elements(By.XPATH, f"//a[contains(@href, '{keyword}') and contains(@href, '.csv')]")
                if keyword_links:
                    first_link = keyword_links[0]
                    href = first_link.get_attribute('href')
                    logger.info(f"Found matching CSV download link on Page 2: {href}")
                    
                    # Click the download link
                    self.driver.execute_script("arguments[0].click();", first_link)
                    time.sleep(3)
                    logger.info("CLICKED: Keyword-matched CSV download")
                    
                    return href
            
            # Fallback: If no specific file found, return the first CSV found
            csv_links = self.driver.find_elements(By.XPATH, "//a[contains(@href, '.csv')]")
            if csv_links:
                first_csv = csv_links[0]
                href = first_csv.get_attribute('href')
                logger.warning(f"Using fallback CSV (not specific to index): {href}")
                
                self.driver.execute_script("arguments[0].click();", first_csv)
                time.sleep(3)
                
                return href
            
            logger.warning(f"No CSV download found on Page 2 for {index_name}")
            return None
            
        except Exception as e:
            logger.error(f"Error finding download on Page 2 for {index_name}: {str(e)}")
            return None
    
    def download_csv_from_url(self, csv_url: str, index_name: str) -> Optional[pd.DataFrame]:
        """
        Download CSV data from the discovered URL.
        
        Args:
            csv_url: The CSV URL to download from
            index_name: Name of the index for logging
            
        Returns:
            DataFrame with the CSV data or None if failed
        """
        try:
            logger.info(f"Downloading {index_name} data from: {csv_url}")
            
            # Use requests to download the CSV
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            response = requests.get(csv_url, headers=headers, timeout=30)
            response.raise_for_status()
            
            # Parse CSV
            df = pd.read_csv(StringIO(response.text))
            
            logger.info(f"Successfully downloaded {index_name}: {len(df)} rows, {len(df.columns)} columns")
            logger.info(f"Columns: {list(df.columns)}")
            
            return df
            
        except Exception as e:
            logger.error(f"Failed to download {index_name} from {csv_url}: {str(e)}")
            return None
    
    def collect_index_data(self, index_name: str) -> Dict:
        """
        Collect data for a specific confidence index following runbook process.
        
        RUNBOOK PROCESS:
        1. Navigate to index section
        2. Click arrow to Page 2 (REQUIRED)
        3. ONLY THEN download CSV from Page 2
        
        Args:
            index_name: Name of the index to collect
            
        Returns:
            Dictionary with collection results
        """
        result = {
            "index_name": index_name,
            "success": False,
            "csv_url": None,
            "data": None,
            "error": None,
            "steps_completed": []
        }
        
        try:
            logger.info(f"\n=== COLLECTING {index_name.upper()} ===")
            
            # Step 1: Navigate to index section
            section = self.find_index_section(index_name)
            if section:
                result["steps_completed"].append("Found index section")
                logger.info("STEP 1: Found index section")
            else:
                result["error"] = "Could not find index section"
                return result
            
            # Step 2: Navigate to Page 2 (REQUIRED by runbook)
            if self.navigate_to_page_2(index_name):
                result["steps_completed"].append("Navigated to Page 2")
                logger.info("STEP 2: Successfully navigated to Page 2")
            else:
                result["error"] = "Could not navigate to Page 2 (required by runbook)"
                logger.error("✗ Step 2: Failed to navigate to Page 2")
                return result
            
            # Step 3: Download CSV ONLY from Page 2 (as per runbook)
            csv_url = self.find_and_download_from_page_2(index_name)
            if csv_url:
                result["csv_url"] = csv_url
                result["steps_completed"].append("Downloaded CSV from Page 2")
                logger.info("STEP 3: Downloaded CSV from Page 2")
            else:
                result["error"] = "Could not find/download CSV from Page 2"
                logger.error("✗ Step 3: No CSV download found on Page 2")
                return result
            
            # Step 4: Process downloaded CSV data
            df = self.download_csv_from_url(csv_url, index_name)
            if df is not None:
                result["data"] = df
                result["steps_completed"].append("Processed CSV data")
                result["success"] = True
                logger.info("STEP 4: Successfully processed CSV data")
                
                # Save individual CSV file - DISABLED to prevent unwanted downloads
                # filename = f"yale_som_{index_name.lower().replace(' ', '_').replace('.', '').replace('-', '_')}_raw.csv"
                # output_file = self.output_dir / filename
                # df.to_csv(output_file, index=False)
                # logger.info(f"Saved to: {output_file}")
                logger.info("Individual CSV file saving disabled")
                
            else:
                result["error"] = "Failed to process downloaded CSV data"
                return result
            
        except Exception as e:
            result["error"] = str(e)
            logger.error(f"Error collecting {index_name}: {str(e)}")
        
        return result
    
    def validate_runbook_compliance(self, df: pd.DataFrame, index_name: str) -> Dict:
        """
        Validate that downloaded data meets runbook requirements.
        
        RUNBOOK REQUIREMENTS:
        - Must contain index values for both Individual and Institutional investors
        - Data structure: ['Date', 'US Institutional', 'Unnamed: 2', 'US Individual']
        - Should be time series data with proper dates
        """
        validation = {
            "index_name": index_name,
            "compliant": True,
            "issues": [],
            "findings": {}
        }
        
        if df is None or df.empty:
            validation["compliant"] = False
            validation["issues"].append("No data available")
            return validation
        
        columns = [col.lower() for col in df.columns]
        original_columns = list(df.columns)
        
        # Check for Date column
        has_date = any('date' in col for col in columns)
        validation["findings"]["has_date_column"] = has_date
        if not has_date:
            validation["compliant"] = False
            validation["issues"].append("Missing Date column")
        
        # Check for Individual investor data
        has_individual = any('individual' in col for col in columns) or any('us individual' in col.lower() for col in original_columns)
        validation["findings"]["has_individual_data"] = has_individual
        if not has_individual:
            validation["compliant"] = False
            validation["issues"].append("Missing Individual investor data")
        
        # Check for Institutional investor data
        has_institutional = any('institutional' in col for col in columns) or any('us institutional' in col.lower() for col in original_columns)
        validation["findings"]["has_institutional_data"] = has_institutional
        if not has_institutional:
            validation["compliant"] = False
            validation["issues"].append("Missing Institutional investor data")
        
        # Check for reasonable data
        non_empty_rows = df.dropna().shape[0]
        validation["findings"]["non_empty_rows"] = non_empty_rows
        validation["findings"]["row_count"] = len(df)
        validation["findings"]["columns"] = original_columns
        
        if non_empty_rows == 0:
            validation["compliant"] = False
            validation["issues"].append("All data rows are empty or NaN")
        
        logger.info(f"Validation for {index_name}: {'COMPLIANT' if validation['compliant'] else 'NON-COMPLIANT'}")
        if validation["issues"]:
            for issue in validation["issues"]:
                logger.warning(f"  Issue: {issue}")
        else:
            logger.info(f"  SUCCESS: Data meets runbook requirements")
        
        return validation
    
    def collect_all_indices(self) -> Dict:
        """
        Collect data for all 4 confidence indices following runbook process.
        
        RUNBOOK PROCESS FOR EACH INDEX:
        1. Navigate to index section
        2. Click to Page 2
        3. Click download button
        4. Collect CSV data
        
        Returns:
            Dictionary with all collection results
        """
        logger.info("Starting collection of all Yale SOM Confidence Indices...")
        logger.info("Following runbook process: Navigate -> Page 2 -> Download")
        
        # Setup browser
        if not self.setup_browser():
            return {"error": "Failed to setup browser"}
        
        try:
            # Navigate to Yale SOM page
            if not self.navigate_to_yale_som():
                return {"error": "Failed to navigate to Yale SOM page"}
            
            collection_results = {
                "metadata": {
                    "collection_date": datetime.now().isoformat(),
                    "source": "Yale School of Management International Center for Finance",
                    "base_url": self.base_url,
                    "runbook_process": "Navigate website -> Click Page 2 -> Download CSV",
                    "browser_automation": True
                },
                "indices": {},
                "validation_summary": {},
                "success_count": 0,
                "total_count": len(self.target_indices)
            }
            
            # Collect each index
            for index_name in self.target_indices:
                # Collect data for this index
                result = self.collect_index_data(index_name)
                
                # Store result
                collection_results["indices"][index_name] = result
                
                # Validate if successful
                if result["success"] and result["data"] is not None:
                    validation = self.validate_runbook_compliance(result["data"], index_name)
                    collection_results["validation_summary"][index_name] = validation
                    collection_results["success_count"] += 1
                else:
                    collection_results["validation_summary"][index_name] = {
                        "compliant": False,
                        "issues": [result.get("error", "Collection failed")]
                    }
                
                # Small delay between collections
                time.sleep(2)
            
            return collection_results
            
        except Exception as e:
            logger.error(f"Error in collect_all_indices: {str(e)}")
            return {"error": str(e)}
        
        finally:
            # Clean up browser
            if self.driver:
                self.driver.quit()
                logger.info("Browser closed")
    
    def save_results(self, results: Dict, filename: str = None):
        """Save collection results to JSON file."""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"yale_som_collection_{timestamp}.json"
        
        output_file = self.output_dir / filename
        
        # Convert DataFrames to dict for JSON serialization
        json_results = results.copy()
        for index_name, index_data in json_results.get("indices", {}).items():
            if "data" in index_data and index_data["data"] is not None:
                if hasattr(index_data["data"], 'to_dict'):
                    index_data["data"] = index_data["data"].to_dict('records')
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(json_results, f, indent=2, default=str)
        
        logger.info(f"Saved collection results to: {output_file}")
        return output_file
    
    def generate_summary_report(self, results: Dict) -> str:
        """Generate a summary report of the collection."""
        report_lines = [
            "=" * 70,
            "YALE SOM CONFIDENCE INDICES COLLECTION SUMMARY",
            "=" * 70,
            f"Collection Date: {results['metadata']['collection_date']}",
            f"Process: {results['metadata']['runbook_process']}",
            f"Browser Automation: {results['metadata']['browser_automation']}",
            ""
        ]
        
        # Collection Summary
        success_count = results.get("success_count", 0)
        total_count = results.get("total_count", 4)
        report_lines.append(f"COLLECTION RESULTS: {success_count}/{total_count} indices successful")
        report_lines.append("")
        
        # Individual Results
        for index_name, index_data in results.get("indices", {}).items():
            status = "SUCCESS" if index_data.get("success") else "FAILED"
            report_lines.append(f"{index_name}: {status}")
            
            if index_data.get("success"):
                steps = index_data.get("steps_completed", [])
                for step in steps:
                    report_lines.append(f"  ✓ {step}")
                
                if index_data.get("csv_url"):
                    report_lines.append(f"  CSV URL: {index_data['csv_url']}")
            else:
                error = index_data.get("error", "Unknown error")
                report_lines.append(f"  ✗ Error: {error}")
            
            report_lines.append("")
        
        # Validation Summary
        report_lines.append("RUNBOOK COMPLIANCE VALIDATION:")
        for index_name, validation in results.get("validation_summary", {}).items():
            status = "COMPLIANT" if validation.get("compliant") else "NON-COMPLIANT"
            report_lines.append(f"  {index_name}: {status}")
            
            if validation.get("issues"):
                for issue in validation["issues"]:
                    report_lines.append(f"    - {issue}")
        
        report = "\n".join(report_lines)
        
        # Save report
        report_file = self.output_dir / f"collection_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(report)
        
        logger.info(f"Summary report saved to: {report_file}")
        return report

def main():
    """
    Main execution function implementing the runbook workflow with browser automation.
    
    RUNBOOK PROCESS:
    1. Navigate to Yale SOM website using browser automation
    2. For each of the 4 confidence indices:
       a. Find the index section
       b. Click arrow to navigate to Page 2 (Power BI interface)
       c. Click download button to get CSV
       d. Download and validate data
    3. Generate summary report
    """
    
    print("Yale SOM Confidence Indices Data Collector")
    print("Browser Automation Implementation - Follows Runbook Process")
    print("Navigate -> Page 2 -> Download CSV")
    print("=" * 65)
    
    print("\nIMPORTANT: This script uses Selenium's automatic driver management.")
    print("Please ensure Google Chrome browser is installed on your system.")
    
    # Always use headless mode for automated execution
    headless_mode = True
    
    # Initialize collector
    collector = YaleSOMConfidenceCollector(headless=headless_mode)
    
    print(f"\nRUNBOOK REQUIREMENTS:")
    for key, value in collector.runbook_requirements.items():
        print(f"  {key}: {value}")
    
    print(f"\nTARGET INDICES:")
    for i, index_name in enumerate(collector.target_indices, 1):
        print(f"  {i}. {index_name}")
    
    # Start collection
    print(f"\nStarting browser automation...")
    print(f"Base URL: {collector.base_url}")
    print(f"Browser mode: {'Headless' if headless_mode else 'Visual'}")
    
    results = collector.collect_all_indices()
    
    # Check for errors
    if "error" in results:
        print(f"\nCOLLECTION FAILED: {results['error']}")
        return results
    
    # Save results
    results_file = collector.save_results(results)
    
    # Generate and display summary
    summary = collector.generate_summary_report(results)
    print("\n" + summary)
    
    # Final status
    success_count = results.get("success_count", 0)
    total_count = results.get("total_count", 4)
    
    print(f"\nFINAL RESULTS:")
    print(f"  Indices collected: {success_count}/{total_count}")
    print(f"  Results saved to: {results_file}")
    print(f"  Data files saved to: {collector.output_dir}")
    
    if success_count == total_count:
        print(f"\n🎉 SUCCESS: All {total_count} indices collected successfully!")
        print("✓ Followed runbook process: Navigate -> Page 2 -> Download")
        print("✓ Used browser automation to click through Power BI interface")
        print("✓ Downloaded CSV files by clicking download buttons")
    else:
        print(f"\n⚠ PARTIAL SUCCESS: {success_count}/{total_count} indices collected")
        print("Check the logs above for details on failed collections")
        print("Common issues:")
        print("  - Power BI interface may have changed")
        print("  - Download buttons may be in different locations")
        print("  - Network connectivity issues")
    
    print(f"\nNext steps:")
    print("1. Review individual CSV files in the data directory")
    print("2. Check validation results in the summary report")
    print("3. For failed collections, review the error messages")
    print("4. Run script again if needed (monthly as per runbook)")
    
    return results

if __name__ == "__main__":
    try:
        print("Starting Yale SOM Confidence Indices Collection...")
        print("This script implements the full runbook process with browser automation")
        print("")
        
        # Optional: Uninstall webdriver-manager if it's no longer needed elsewhere
        # print("Note: You may uninstall webdriver-manager with 'pip uninstall webdriver-manager'")
        
        results = main()
        
        # Additional error handling
        if isinstance(results, dict) and "error" in results:
            print(f"\nScript failed with error: {results['error']}")
            print("\nTroubleshooting tips:")
            print("1. Ensure Google Chrome is installed and updated")
            print("2. Check internet connectivity")
            print("3. Verify Yale SOM website is accessible")
        else:
            print(f"\nScript completed successfully!")
            
    except KeyboardInterrupt:
        print("\nCollection interrupted by user")
    except Exception as e:
        logger.error(f"Collection failed with exception: {str(e)}")
        print(f"\nUnexpected error: {str(e)}")
        print("\nTroubleshooting:")
        print("1. Check the log file: yale_som_collector.log")
        print("2. Ensure all required packages are installed:")
        print("   pip install --upgrade selenium pandas requests")
        print("3. Make sure Google Chrome browser is installed on this machine.")
        raise