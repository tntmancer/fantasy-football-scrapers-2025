import json
import time
import re
import logging
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class RingerScraper:
    def __init__(self, headless=True):
        self.driver = None
        self.headless = headless
        self.setup_driver()
    
    def setup_driver(self):
        """Setup Chrome WebDriver with appropriate options"""
        try:
            chrome_options = Options()
            
            if self.headless:
                chrome_options.add_argument("--headless")
            
            chrome_options.add_argument("--no-sandbox")
            chrome_options.add_argument("--disable-dev-shm-usage")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--window-size=1920,1080")
            chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebDriver/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
            
            service = Service(ChromeDriverManager().install())
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            self.driver.implicitly_wait(10)
            
            logger.info("Chrome WebDriver initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize WebDriver: {e}")
            raise
    
    def wait_for_players_to_load(self, timeout=30):
        """Wait for player cards to load on the page"""
        try:
            logger.info("Waiting for player data to load...")
            wait = WebDriverWait(self.driver, timeout)
            element = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "div[data-index]")))
            logger.info("Found initial player elements")
            time.sleep(3)
            return True
        except TimeoutException:
            logger.error("Timeout waiting for player elements to load")
            return False
        except Exception as e:
            logger.error(f"Error waiting for players to load: {e}")
            return False
    
    def extract_current_players(self, all_players, seen_data_indices):
        """Extract players currently visible on screen"""
        new_players_count = 0
        try:
            current_elements = self.driver.find_elements(By.CSS_SELECTOR, "div[data-index]")
            
            for element in current_elements:
                try:
                    data_index = element.get_attribute('data-index')
                    if data_index and data_index not in seen_data_indices:
                        player_data = self.extract_player_from_element(element)
                        if player_data and 'rank' in player_data:
                            rank = player_data['rank']
                            # Avoid rank duplicates
                            if rank not in all_players:
                                all_players[rank] = player_data
                                seen_data_indices.add(data_index)
                                new_players_count += 1
                except Exception as e:
                    logger.debug(f"Error extracting single player: {e}")
                    continue
                    
        except Exception as e:
            logger.debug(f"Error in extract_current_players: {e}")
        
        return new_players_count
    
    def scroll_and_extract(self):
        """Scrolling with real-time extraction"""
        try:
            logger.info("Starting SCROLLING with real-time extraction...")

            all_players = {}
            seen_data_indices = set()
            
            # Extract initial players
            initial_new = self.extract_current_players(all_players, seen_data_indices)
            logger.info(f"Extracted {initial_new} initial players")

            # Scrolling parameters
            scroll_step = 400      # Small steps for better lazy loading
            scroll_pause = 1.2     # Short pause for speed
            max_scrolls = 300      # Many small steps
            stagnant_limit = 12    # Tolerance for no new players
            
            scroll_count = 0
            stagnant_count = 0
            last_scroll_pos = 0
            stuck_count = 0
            
            while scroll_count < max_scrolls and stagnant_count < stagnant_limit:
                scroll_count += 1
                players_before = len(all_players)
                
                # Get current scroll position
                current_pos = self.driver.execute_script("return window.pageYOffset;")
                
                # Scroll down
                self.driver.execute_script(f"window.scrollBy(0, {scroll_step});")
                time.sleep(scroll_pause)
                
                # Extract players from current view
                new_players = self.extract_current_players(all_players, seen_data_indices)
                
                # Check for progress
                if len(all_players) > players_before:
                    logger.info(f"Scroll {scroll_count}: +{new_players} players → Total: {len(all_players)}")
                    stagnant_count = 0  # Reset stagnant counter
                    stuck_count = 0     # Reset stuck counter
                else:
                    stagnant_count += 1
                
                # Check if scroll position is stuck
                new_pos = self.driver.execute_script("return window.pageYOffset;")
                if new_pos == last_scroll_pos:
                    stuck_count += 1
                    if stuck_count >= 3:
                        logger.info("Position stuck - trying jump scroll")
                        self.driver.execute_script(f"window.scrollBy(0, {scroll_step * 4});")
                        time.sleep(2)
                        stuck_count = 0
                else:
                    stuck_count = 0
                    last_scroll_pos = new_pos
                
                # Progress updates
                if scroll_count % 25 == 0:
                    logger.info(f"Progress: {len(all_players)} players after {scroll_count} scrolls (stagnant: {stagnant_count})")
                
                # Check if we've reached bottom
                page_height = self.driver.execute_script("return document.body.scrollHeight;")
                if new_pos >= page_height - 200:  # Near bottom
                    logger.info("Near bottom of page - final extraction attempts")
                    for i in range(5):
                        self.driver.execute_script("window.scrollBy(0, 100);")
                        time.sleep(0.8)
                        final_new = self.extract_current_players(all_players, seen_data_indices)
                        if final_new > 0:
                            logger.info(f"Found {final_new} more at bottom!")
                            stagnant_count = 0
                    break
                
                # Safety limit
                if len(all_players) >= 800:
                    logger.info(f"Reached {len(all_players)} players - excellent coverage!")
                    break
            
            logger.info(f"Extraction complete: {len(all_players)} total unique players!")
            return all_players
            
        except Exception as e:
            logger.error(f"Error in scrolling: {e}")
            return all_players if 'all_players' in locals() else {}
    
    def extract_player_from_element(self, element):
        """Extract player data from The Ringer's grid layout"""
        try:
            player_data = {}
            
            # Get rank from data-index attribute
            try:
                data_index = element.get_attribute('data-index')
                if data_index:
                    player_data['rank'] = int(data_index) + 1
            except:
                pass
            
            # Find grid cells
            try:
                card_divs = element.find_elements(By.CSS_SELECTOR, "div.bg-card")
                
                for i, card_div in enumerate(card_divs):
                    try:
                        if i == 0:  # Rank
                            if 'rank' not in player_data:
                                rank_p = card_div.find_element(By.TAG_NAME, "p")
                                rank_text = rank_p.text.strip()
                                if rank_text.isdigit():
                                    player_data['rank'] = int(rank_text)
                        elif i == 2:  # Name
                            name_p = card_div.find_element(By.TAG_NAME, "p")
                            name_text = name_p.text.strip()
                            if name_text and len(name_text) > 2:
                                player_data['name'] = name_text
                        elif i == 3:  # Team
                            team_img = card_div.find_element(By.TAG_NAME, "img")
                            team_alt = team_img.get_attribute('alt')
                            if team_alt and 'headshot' not in team_alt.lower():
                                team_abbr = self.team_name_to_abbreviation(team_alt)
                                player_data['team'] = team_abbr or team_alt
                        elif i == 4:  # Position
                            position_span = card_div.find_element(By.TAG_NAME, "span")
                            position_text = position_span.text.strip().upper()
                            pos_match = re.search(r'^(QB|RB|WR|TE|K|DST|DEF)', position_text)
                            if pos_match:
                                player_data['position'] = pos_match.group(1)
                        elif i == 5:  # Projection
                            proj_p = card_div.find_element(By.TAG_NAME, "p")
                            proj_text = proj_p.text.strip()
                            if proj_text and proj_text.replace('.', '').isdigit():
                                player_data['projection'] = float(proj_text) if '.' in proj_text else int(proj_text)
                        elif i == 6:  # Price
                            price_p = card_div.find_element(By.TAG_NAME, "p")
                            price_text = price_p.text.strip()
                            if price_text:
                                player_data['price'] = price_text
                    except:
                        continue
            except:
                pass
            
            if 'name' in player_data and len(player_data) >= 2:
                return player_data
            return None
            
        except Exception as e:
            logger.debug(f"Error extracting player: {e}")
            return None
    
    def team_name_to_abbreviation(self, team_name):
        """Convert team name to abbreviation"""
        team_mapping = {
            'Bills': 'BUF', 'Dolphins': 'MIA', 'Patriots': 'NE', 'Jets': 'NYJ',
            'Ravens': 'BAL', 'Bengals': 'CIN', 'Browns': 'CLE', 'Steelers': 'PIT',
            'Texans': 'HOU', 'Colts': 'IND', 'Jaguars': 'JAC', 'Titans': 'TEN',
            'Broncos': 'DEN', 'Chiefs': 'KC', 'Raiders': 'LV', 'Chargers': 'LAC',
            'Cowboys': 'DAL', 'Giants': 'NYG', 'Eagles': 'PHI', 'Commanders': 'WAS',
            'Bears': 'CHI', 'Lions': 'DET', 'Packers': 'GB', 'Vikings': 'MIN',
            'Falcons': 'ATL', 'Panthers': 'CAR', 'Saints': 'NO', 'Buccaneers': 'TB',
            'Cardinals': 'ARI', '49ers': 'SF', 'Seahawks': 'SEA', 'Rams': 'LAR'
        }
        
        if team_name in team_mapping:
            return team_mapping[team_name]
        
        for full_name, abbrev in team_mapping.items():
            if full_name.lower() in team_name.lower():
                return abbrev
        
        return None
    
    def scrape_rankings(self, url):
        """Main scraping method"""
        try:
            logger.info(f"Loading page: {url}")
            self.driver.get(url)
            
            if not self.wait_for_players_to_load():
                logger.error("Players failed to load")
                return []
            
            all_players = self.scroll_and_extract()
            
            # Convert to sorted list
            rankings = list(all_players.values())
            rankings = sorted(rankings, key=lambda x: x.get('rank', 999))
            
            logger.info(f"Final result: {len(rankings)} total unique players extracted!")
            return rankings
            
        except Exception as e:
            logger.error(f"Error scraping: {e}")
            return []
    

    def save_to_json(self, rankings, filename='ringer_ff_rankings_2025.json'):
        """Save rankings to JSON"""
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump({
                    'source': 'The Ringer Fantasy Football Rankings 2025',
                    'scraped_at': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'total_players': len(rankings),
                    'rankings': rankings
                }, f, indent=2, ensure_ascii=False)
            logger.info(f"Saved {len(rankings)} players to {filename}")
            return True
        except Exception as e:
            logger.error(f"Save error: {e}")
            return False

    def save_to_csv(self, rankings, filename='ringer_ff_rankings_2025.csv'):
        """Save rankings to CSV"""
        import csv
        try:
            if not rankings:
                logger.error("No rankings data to save to CSV.")
                return False
            # Determine all possible keys for columns
            keys = set()
            for player in rankings:
                keys.update(player.keys())
            # Consistent column order
            columns = ['rank', 'name', 'team', 'position', 'projection', 'price']
            # Add any extra keys
            for k in keys:
                if k not in columns:
                    columns.append(k)
            with open(filename, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=columns)
                writer.writeheader()
                for player in rankings:
                    writer.writerow(player)
            logger.info(f"Saved {len(rankings)} players to {filename}")
            return True
        except Exception as e:
            logger.error(f"CSV save error: {e}")
            return False
    
    def close(self):
        """Close WebDriver"""
        if self.driver:
            self.driver.quit()
            logger.info("WebDriver closed")

def main():
    """Main function"""
    scraper = None
    try:
        scraper = RingerScraper(headless=True)
        
        url = input("Enter The Ringer fantasy football rankings URL: ").strip()
        if not url:
            print("Please provide a valid URL")
            return
        
        print("\nOPTIMIZED SCRAPER - Real-time extraction during scrolling!")
        rankings = scraper.scrape_rankings(url)

        if rankings:
            # Save to JSON
            scraper.save_to_json(rankings)
            # Save to CSV
            scraper.save_to_csv(rankings)

            print(f"\nSUCCESS: Scraped {len(rankings)} players!")

            # Show position breakdown
            positions = {}
            for player in rankings:
                pos = player.get('position', 'Unknown')
                positions[pos] = positions.get(pos, 0) + 1

            print(f"\nPosition breakdown:")
            for pos, count in sorted(positions.items(), key=lambda x: x[1], reverse=True):
                print(f"  {pos}: {count}")

            print(f"\nTop 15 players:")
            for i, player in enumerate(rankings[:15], 1):
                rank = player.get('rank', '?')
                name = player.get('name', 'Unknown')
                position = player.get('position', 'N/A')
                team = player.get('team', 'N/A')
                print(f"{rank:3}. {name} - {position} - {team}")

            if len(rankings) >= 200:
                print(f"\nEXCELLENT! {len(rankings)} players is very comprehensive!")
            elif len(rankings) >= 150:
                print(f"\nGOOD! {len(rankings)} players is solid coverage!")
            else:
                print(f"\nGot {len(rankings)} players - may need more optimization.")
        else:
            print("No players were scraped")
    
    except KeyboardInterrupt:
        print("\nInterrupted by user")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if scraper:
            scraper.close()

if __name__ == "__main__":
    main()