import json
import time
import re
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from bs4 import BeautifulSoup

class DatawrapperRankingsScraper:
    def save_to_csv(self, filename="yahoo_ff_rankings_2025.csv"):
        """Save rankings data to CSV file"""
        import csv
        if not self.rankings_data:
            print("No data to save")
            return False
        # Determine all possible keys for columns
        keys = set()
        for player in self.rankings_data:
            keys.update(player.keys())
        # Consistent column order
        columns = ['rank', 'name', 'team', 'position']
        for k in keys:
            if k not in columns:
                columns.append(k)
        try:
            with open(filename, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=columns)
                writer.writeheader()
                for player in self.rankings_data:
                    writer.writerow(player)
            print(f"Successfully saved {len(self.rankings_data)} players to {filename}")
            return True
        except Exception as e:
            print(f"Error saving CSV: {e}")
            return False
    def __init__(self, headless=True):
        """Initialize the DataWrapper rankings scraper"""
        self.driver = None
        self.headless = headless
        self.rankings_data = []
        
    def setup_driver(self):
        """Setup Chrome WebDriver with appropriate options"""
        chrome_options = Options()
        
        if self.headless:
            chrome_options.add_argument("--headless")
        
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        
        try:
            self.driver = webdriver.Chrome(options=chrome_options)
            return True
        except Exception as e:
            print(f"Error setting up Chrome WebDriver: {e}")
            return False

    def find_datawrapper_iframe(self, yahoo_url):
        """
        Find the actual DataWrapper iframe containing the rankings table
        
        Args:
            yahoo_url (str): Yahoo article URL
            
        Returns:
            str: DataWrapper iframe URL or None
        """
        try:
            print(f"Loading Yahoo page: {yahoo_url}")
            self.driver.get(yahoo_url)
            
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            time.sleep(8)
            
            # Get page source to search for DataWrapper URLs
            page_source = self.driver.page_source
            print("Searching page source for DataWrapper content...")
            
            # Look for DataWrapper embed URLs in the HTML source
            datawrapper_patterns = [
                r'https://datawrapper\.dwcdn\.net/([^/\s"]+)/(\d+)/',
                r'datawrapper\.dwcdn\.net/([^/\s"]+)/(\d+)/',
                r'src="([^"]*datawrapper[^"]*)"',
                r'<iframe[^>]*src="([^"]*datawrapper[^"]*)"'
            ]
            
            found_urls = []
            for pattern in datawrapper_patterns:
                matches = re.findall(pattern, page_source, re.IGNORECASE)
                for match in matches:
                    if isinstance(match, tuple) and len(match) == 2:
                        chart_id, version = match
                        datawrapper_url = f"https://datawrapper.dwcdn.net/{chart_id}/{version}/"
                        found_urls.append(datawrapper_url)
                        print(f"Found DataWrapper URL pattern: {datawrapper_url}")
                    elif isinstance(match, str) and "datawrapper" in match.lower():
                        found_urls.append(match)
                        print(f"Found DataWrapper iframe src: {match}")
            
            # Return the first valid DataWrapper URL found
            if found_urls:
                return found_urls[0]
            
            # If no DataWrapper found in source, check visible iframes
            print("No DataWrapper URLs found in page source")
            print("Checking visible iframes...")
            
            all_iframes = self.driver.find_elements(By.TAG_NAME, "iframe")
            print(f"Found {len(all_iframes)} total iframes")
            
            non_analytics_iframes = []
            for i, iframe in enumerate(all_iframes):
                src = iframe.get_attribute("src") or ""
                
                # Skip analytics, ads, and tracking iframes
                skip_terms = ['analytics', 'ads', 'tracking', 'opus', 'gam', 'tbla', 'doubleclick', 'googlesyndication']
                if any(term in src.lower() for term in skip_terms):
                    continue
                
                non_analytics_iframes.append(src)
                print(f"Non-analytics iframe {len(non_analytics_iframes)}: {src}")
            
            # If we have non-analytics iframes, try the first one
            if non_analytics_iframes:
                return non_analytics_iframes[0]
            
            print("No suitable DataWrapper iframe found")
            
            # Save page source for manual inspection
            with open("yahoo_page_source.html", "w", encoding="utf-8") as f:
                f.write(page_source)
            print("Saved Yahoo page source to 'yahoo_page_source.html' for manual inspection")
            
            return None
            
        except Exception as e:
            print(f"Error finding DataWrapper iframe: {e}")
            return None

    def extract_team_from_url(self, img_src):
        """Extract team abbreviation from image URL"""
        if not img_src:
            return "Unknown"
        
        team_mappings = {
            'raiders': 'LV', 'chargers': 'LAC', 'rams': 'LAR',
            'buccaneers': 'TB', 'bears_new': 'CHI', 'bears': 'CHI',
            'washington': 'WAS', 'jets': 'NYJ', 'cardinals': 'ARI'
        }
        
        patterns = [
            r'/2019_([A-Z]{2,3})\.png',
            r'/([a-z_]+)\.png',
            r'/500x500/([a-z_]+)\.png',
            r'([A-Z]{2,3})\.png'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, img_src)
            if match:
                team_name = match.group(1).lower()
                return team_mappings.get(team_name, team_name.upper()[:3])
        
        return "Unknown"

    def scrape_datawrapper_table(self, datawrapper_url):
        """
        Scrape rankings from DataWrapper URL
        
        Args:
            datawrapper_url (str): DataWrapper URL
        """
        try:
            print(f"Loading DataWrapper page: {datawrapper_url}")
            self.driver.get(datawrapper_url)
            
            # Wait for table to load
            time.sleep(8)
            
            # Find tables on the page
            all_tables = self.driver.find_elements(By.TAG_NAME, "table")
            print(f"Found {len(all_tables)} tables on DataWrapper page")
            
            table_element = None
            for i, table in enumerate(all_tables):
                rows = table.find_elements(By.TAG_NAME, "tr")
                print(f"Table {i+1}: {len(rows)} rows")
                
                # Look for a table with substantial content (rankings should have 300+ rows)
                if len(rows) > 100:
                    # Check if it contains fantasy football content
                    try:
                        sample_text = table.text[:500].lower()
                        fantasy_keywords = ['chase', 'jefferson', 'mahomes', 'rb1', 'wr1', 'qb1', 'bijan', 'saquon']
                        
                        if any(keyword in sample_text for keyword in fantasy_keywords):
                            table_element = table
                            print(f"Selected table {i+1} with {len(rows)} rows (contains fantasy content)")
                            break
                        else:
                            print(f"Table {i+1} has {len(rows)} rows but no fantasy keywords")
                    except Exception as e:
                        print(f"Error checking table {i+1} content: {e}")
                        continue
            
            if not table_element:
                print("No suitable rankings table found")
                
                # Save page source for inspection
                with open("datawrapper_debug.html", "w", encoding="utf-8") as f:
                    f.write(self.driver.page_source)
                print("Saved page source to 'datawrapper_debug.html' for inspection")
                return False
            
            # Parse the selected table
            rankings = self.parse_rankings_table(table_element)
            return len(rankings) > 0
            
        except Exception as e:
            print(f"Error scraping DataWrapper table: {e}")
            return False

    def parse_rankings_table(self, table_element):
        """Parse the rankings table element"""
        try:
            print("Parsing rankings table...")
            
            table_html = table_element.get_attribute('outerHTML')
            soup = BeautifulSoup(table_html, 'html.parser')
            
            rows = soup.find_all('tr')
            print(f"Processing {len(rows)} rows")
            
            rankings_data = []
            
            for row in rows:
                try:
                    cells = row.find_all(['th', 'td'])
                    
                    if len(cells) < 4:
                        continue
                    
                    # Extract rank
                    rank_text = cells[0].get_text(strip=True)
                    if not rank_text.isdigit():
                        continue
                    
                    rank = int(rank_text)
                    
                    # Extract player name
                    player_name = cells[1].get_text(strip=True)
                    if not player_name:
                        continue
                    
                    # Extract team
                    team_cell = cells[2]
                    team_text = team_cell.get_text(strip=True)
                    if team_text == "FA":
                        team = "FA"
                    else:
                        img = team_cell.find('img')
                        if img and img.get('src'):
                            team = self.extract_team_from_url(img.get('src'))
                        else:
                            team = "Unknown"
                    
                    # Extract position
                    position = cells[3].get_text(strip=True)
                    
                    player_data = {
                        "rank": rank,
                        "name": player_name,
                        "team": team,
                        "position": position
                    }
                    
                    rankings_data.append(player_data)
                
                except (ValueError, AttributeError):
                    continue
            
            rankings_data.sort(key=lambda x: x['rank'])
            self.rankings_data = rankings_data
            
            print(f"Successfully parsed {len(rankings_data)} players")
            return rankings_data
            
        except Exception as e:
            print(f"Error parsing table: {e}")
            return []

    def save_to_json(self, filename="yahoo_ff_rankings_2025.json"):
        """Save rankings data to JSON file"""
        if not self.rankings_data:
            print("No data to save")
            return False
        
        output_data = {
            "metadata": {
                "title": "Fantasy Football Rankings",
                "total_players": len(self.rankings_data),
                "generated_date": datetime.now().isoformat(),
                "source": "Yahoo Sports Fantasy Football Article",
                "scraping_method": "Selenium + DataWrapper",
                "columns": ["rank", "player_name", "team", "position"]
            },
            "rankings": self.rankings_data
        }
        
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, indent=2, ensure_ascii=False)
            
            print(f"Successfully saved {len(self.rankings_data)} players to {filename}")
            return True
            
        except Exception as e:
            print(f"Error saving JSON: {e}")
            return False

    def print_summary(self):
        """Print summary statistics"""
        if not self.rankings_data:
            return
        
        positions = {}
        teams = {}
        
        for player in self.rankings_data:
            pos_type = re.sub(r'\d+', '', player['position'])
            positions[pos_type] = positions.get(pos_type, 0) + 1
            teams[player['team']] = teams.get(player['team'], 0) + 1
        
        print(f"\nSUMMARY")
        print("=" * 30)
        print(f"Total Players: {len(self.rankings_data)}")
        
        print(f"\nBy Position:")
        for pos, count in sorted(positions.items()):
            print(f"  {pos}: {count}")
        
        print(f"\nTop Teams:")
        for team, count in sorted(teams.items(), key=lambda x: x[1], reverse=True)[:8]:
            print(f"  {team}: {count}")
        
        print(f"\nTop 5 Players:")
        for player in self.rankings_data[:5]:
            print(f"  {player['rank']:3}. {player['name']} ({player['position']}) - {player['team']}")

    def scrape_from_yahoo_url(self, yahoo_url):
        """
        Main method to scrape rankings from Yahoo URL
        
        Args:
            yahoo_url (str): Yahoo article URL containing embedded rankings
        """
        try:
            if not self.setup_driver():
                return False
            
            # Find the DataWrapper iframe in the Yahoo page
            datawrapper_url = self.find_datawrapper_iframe(yahoo_url)
            if not datawrapper_url:
                print("Could not find DataWrapper rankings table in Yahoo page")
                print("The page may not contain an embedded DataWrapper table")
                return False
            
            # Scrape from the DataWrapper URL
            success = self.scrape_datawrapper_table(datawrapper_url)
            if not success:
                return False
            
            # Save results
            json_success = self.save_to_json()
            csv_success = self.save_to_csv()
            if json_success or csv_success:
                self.print_summary()
            return json_success or csv_success
            
        except Exception as e:
            print(f"Error during scraping: {e}")
            return False
        
        finally:
            if self.driver:
                self.driver.quit()

def main():
    """Main function"""
    print("Fantasy Football Rankings Scraper")
    print("=" * 40)
    
    # Check if selenium is installed
    try:
        from selenium import webdriver
        from bs4 import BeautifulSoup
    except ImportError:
        print("Required packages not found. Install with:")
        print("   pip install selenium beautifulsoup4")
        print("   Also install ChromeDriver: https://chromedriver.chromium.org/")
        return
    
    # Get Yahoo URL from user
    yahoo_url = input("Enter Yahoo Fantasy Football article URL: ").strip()
    
    if not yahoo_url:
        print("No URL provided")
        return
    
    # Validate URL
    if not yahoo_url.startswith(('http://', 'https://')):
        yahoo_url = 'https://' + yahoo_url
    
    print(f"Scraping rankings from: {yahoo_url}")
    
    # Run scraping
    scraper = DatawrapperRankingsScraper(headless=True)
    success = scraper.scrape_from_yahoo_url(yahoo_url)
    
    if success:
        print("\nScraping completed successfully!")
        print("Rankings saved to 'yahoo_ff_rankings_2025.json' and 'yahoo_ff_rankings_2025.csv'")
    else:
        print("\nScraping failed")
        print("The page may not contain an embedded DataWrapper rankings table")
        print("Check 'datawrapper_debug.html' if created for manual inspection")

if __name__ == "__main__":
    main()