#!/usr/bin/env python3
"""
Yale SOM Confidence Indices Data Pipeline Orchestrator

This orchestrator coordinates the complete workflow:
1. Data Collection (main.py) - Downloads Yale SOM confidence indices data
2. Data Mapping (map.py) - Processes and maps data to standardized format

Architecture:
- main.py: YaleSOMConfidenceCollector class for web scraping
- map.py: Data processing and mapping functions  
- orchestrator.py: Workflow coordination and error handling
"""

import os
import sys
import logging
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
import subprocess
import time

# Import the main components
try:
    from main import YaleSOMConfidenceCollector
    from map import create_mapped_file
except ImportError as e:
    print(f"Error importing required modules: {e}")
    print("Ensure main.py and map.py are in the same directory")
    sys.exit(1)

# Configure logging for orchestrator
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('orchestrator.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('orchestrator')


class YaleSOMDataPipeline:
    """
    Orchestrates the complete Yale SOM data collection and processing pipeline.
    
    Workflow:
    1. Initialize data collection environment
    2. Run Yale SOM data collector (main.py)
    3. Validate collected data
    4. Run data mapper (map.py)
    5. Generate final reports
    """
    
    def __init__(self, output_dir: str = "data", headless: bool = True):
        """Initialize the pipeline orchestrator."""
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.headless = headless
        
        # Pipeline state tracking
        self.pipeline_state = {
            "start_time": None,
            "end_time": None,
            "collection_results": None,
            "mapping_results": None,
            "errors": [],
            "success": False
        }
        
        # Expected files from collection phase
        self.expected_source_files = [
            "icf_stock_market_confidence_index_table.csv",
            "icf_stock_market_crash_index_table.csv",
            "icf_stock_market_dips_index_table.csv",
            "icf_stock_market_valuation_index_table.csv"
        ]
        
    def run_pipeline(self) -> Dict[str, Any]:
        """
        Execute the complete data pipeline.
        
        Returns:
            Dict containing pipeline execution results
        """
        self.pipeline_state["start_time"] = datetime.now().isoformat()
        logger.info("=" * 70)
        logger.info("YALE SOM DATA PIPELINE ORCHESTRATOR STARTED")
        logger.info("=" * 70)
        
        try:
            # Phase 1: Data Collection
            logger.info("\n🔄 PHASE 1: Data Collection")
            collection_success = self._run_data_collection()
            
            if not collection_success:
                self.pipeline_state["errors"].append("Data collection failed")
                return self._finalize_pipeline()
            
            # Phase 2: Data Validation
            logger.info("\n🔍 PHASE 2: Data Validation")
            validation_success = self._validate_collected_data()
            
            if not validation_success:
                self.pipeline_state["errors"].append("Data validation failed")
                return self._finalize_pipeline()
            
            # Phase 3: Data Mapping
            logger.info("\n🗺️  PHASE 3: Data Mapping and Processing")
            mapping_success = self._run_data_mapping()
            
            if not mapping_success:
                self.pipeline_state["errors"].append("Data mapping failed")
                return self._finalize_pipeline()
            
            # Phase 4: Final Validation
            logger.info("\n✅ PHASE 4: Final Output Validation")
            final_validation = self._validate_final_output()
            
            if final_validation:
                self.pipeline_state["success"] = True
                logger.info("🎉 PIPELINE COMPLETED SUCCESSFULLY!")
            else:
                self.pipeline_state["errors"].append("Final output validation failed")
            
        except Exception as e:
            error_msg = f"Pipeline failed with exception: {str(e)}"
            logger.error(error_msg)
            self.pipeline_state["errors"].append(error_msg)
        
        return self._finalize_pipeline()
    
    def _run_data_collection(self) -> bool:
        """Execute the data collection phase using main.py functionality."""
        try:
            logger.info("Initializing Yale SOM data collector...")
            
            # Initialize collector with same parameters as main.py
            collector = YaleSOMConfidenceCollector(
                output_dir=str(self.output_dir),
                headless=self.headless
            )
            
            logger.info(f"Target indices: {len(collector.target_indices)}")
            for i, index in enumerate(collector.target_indices, 1):
                logger.info(f"  {i}. {index}")
            
            # Run collection
            logger.info("Starting data collection from Yale SOM...")
            results = collector.collect_all_indices()
            
            # Store results
            self.pipeline_state["collection_results"] = results
            
            # Check for collection errors
            if "error" in results:
                logger.error(f"Collection failed: {results['error']}")
                return False
            
            # Validate collection success
            success_count = results.get("success_count", 0)
            total_count = results.get("total_count", 4)
            
            logger.info(f"Collection completed: {success_count}/{total_count} indices collected")
            
            if success_count == 0:
                logger.error("No data was collected successfully")
                return False
            elif success_count < total_count:
                logger.warning(f"Partial collection: {success_count}/{total_count}")
            
            return True
            
        except Exception as e:
            logger.error(f"Data collection failed: {str(e)}")
            return False
    
    def _validate_collected_data(self) -> bool:
        """Validate that the expected source files were created."""
        try:
            logger.info("Validating collected data files...")
            
            found_files = []
            missing_files = []
            
            # Check each expected file in all possible locations
            search_paths = [
                self.output_dir,
                Path("."),
                Path("downloaded data"),
                Path("downloaded_yale_data")
            ]
            
            for expected_file in self.expected_source_files:
                file_found = False
                for search_path in search_paths:
                    if search_path.exists():
                        file_path = search_path / expected_file
                        if file_path.exists():
                            found_files.append(str(file_path))
                            file_found = True
                            logger.info(f"  ✓ Found: {file_path}")
                            break
                
                if not file_found:
                    missing_files.append(expected_file)
                    logger.warning(f"  ✗ Missing: {expected_file}")
            
            if missing_files:
                logger.warning(f"Missing {len(missing_files)} expected files: {missing_files}")
                if len(found_files) == 0:
                    logger.error("No source data files found - cannot proceed")
                    return False
                else:
                    logger.info(f"Found {len(found_files)} files - proceeding with available data")
            
            logger.info(f"Data validation completed: {len(found_files)}/{len(self.expected_source_files)} files available")
            return True
            
        except Exception as e:
            logger.error(f"Data validation failed: {str(e)}")
            return False
    
    def _run_data_mapping(self) -> bool:
        """Execute the data mapping phase using map.py functionality."""
        try:
            logger.info("Starting data mapping and processing...")
            
            # Change to the correct directory for map.py execution
            original_dir = os.getcwd()
            
            try:
                # Run the mapping function
                logger.info("Executing data mapping function...")
                create_mapped_file()
                
                # Check if output was created
                mapped_file = Path("mapped_data.csv")
                if mapped_file.exists():
                    logger.info(f"✓ Mapped data file created: {mapped_file}")
                    logger.info(f"  File size: {mapped_file.stat().st_size} bytes")
                    
                    self.pipeline_state["mapping_results"] = {
                        "output_file": str(mapped_file),
                        "file_size": mapped_file.stat().st_size,
                        "created_at": datetime.now().isoformat()
                    }
                    
                    return True
                else:
                    logger.error("Mapped data file was not created")
                    return False
                    
            finally:
                # Always return to original directory
                os.chdir(original_dir)
                
        except Exception as e:
            logger.error(f"Data mapping failed: {str(e)}")
            return False
    
    def _validate_final_output(self) -> bool:
        """Validate the final mapped output file."""
        try:
            mapped_file = Path("mapped_data.csv")
            
            if not mapped_file.exists():
                logger.error("Final output file 'mapped_data.csv' not found")
                return False
            
            # Basic file validation
            file_size = mapped_file.stat().st_size
            if file_size == 0:
                logger.error("Final output file is empty")
                return False
            
            logger.info(f"✓ Final output validation passed")
            logger.info(f"  Output file: {mapped_file}")
            logger.info(f"  File size: {file_size:,} bytes")
            
            # Try to read and validate structure
            try:
                import pandas as pd
                df = pd.read_csv(mapped_file, header=[0, 1], index_col=0)
                logger.info(f"  Data rows: {len(df)}")
                logger.info(f"  Data columns: {len(df.columns)}")
                
                # Check for expected columns based on map.py HEADER_MAPPING
                expected_series = [
                    'USA.YALESOMCI.INSTINV.ONEYRINDX.M',
                    'USA.YALESOMCI.INSTINV.VALINDX.M',
                    'USA.YALESOMCI.INSTINV.BUYDIPSINDX.M',
                    'USA.YALESOMCI.INSTINV.CRASHINDX.M',
                    'USA.YALESOMCI.INDVINV.ONEYRINDX.M',
                    'USA.YALESOMCI.INDVINV.VALINDX.M',
                    'USA.YALESOMCI.INDVINV.BUYDIPSINDX.M',
                    'USA.YALESOMCI.INDVINV.CRASHINDX.M'
                ]
                
                found_series = [col[0] for col in df.columns if col[0] in expected_series]
                logger.info(f"  Found series: {len(found_series)}/{len(expected_series)}")
                
            except Exception as validation_error:
                logger.warning(f"Could not validate file structure: {validation_error}")
            
            return True
            
        except Exception as e:
            logger.error(f"Final output validation failed: {str(e)}")
            return False
    
    def _finalize_pipeline(self) -> Dict[str, Any]:
        """Finalize pipeline execution and generate summary."""
        self.pipeline_state["end_time"] = datetime.now().isoformat()
        
        # Calculate execution time
        start_time = datetime.fromisoformat(self.pipeline_state["start_time"])
        end_time = datetime.fromisoformat(self.pipeline_state["end_time"])
        duration = end_time - start_time
        
        self.pipeline_state["duration_seconds"] = duration.total_seconds()
        
        # Generate summary
        logger.info("\n" + "=" * 70)
        logger.info("PIPELINE EXECUTION SUMMARY")
        logger.info("=" * 70)
        logger.info(f"Status: {'SUCCESS' if self.pipeline_state['success'] else 'FAILED'}")
        logger.info(f"Duration: {duration}")
        logger.info(f"Start Time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"End Time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        
        if self.pipeline_state["errors"]:
            logger.info(f"Errors ({len(self.pipeline_state['errors'])}):")
            for i, error in enumerate(self.pipeline_state["errors"], 1):
                logger.info(f"  {i}. {error}")
        
        # Collection summary
        if self.pipeline_state["collection_results"]:
            collection = self.pipeline_state["collection_results"]
            success_count = collection.get("success_count", 0)
            total_count = collection.get("total_count", 4)
            logger.info(f"Data Collection: {success_count}/{total_count} indices collected")
        
        # Mapping summary
        if self.pipeline_state["mapping_results"]:
            mapping = self.pipeline_state["mapping_results"]
            logger.info(f"Data Mapping: Output created - {mapping['output_file']}")
        
        # Save pipeline state
        state_file = self.output_dir / f"pipeline_state_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        try:
            with open(state_file, 'w') as f:
                json.dump(self.pipeline_state, f, indent=2, default=str)
            logger.info(f"Pipeline state saved to: {state_file}")
        except Exception as e:
            logger.warning(f"Could not save pipeline state: {e}")
        
        logger.info("=" * 70)
        
        return self.pipeline_state


def main():
    """Main entry point for the orchestrator."""
    print("Yale SOM Confidence Indices Data Pipeline Orchestrator")
    print("=" * 60)
    
    # Configuration
    print("\nPipeline Configuration:")
    print("1. Data Collection: Yale SOM website scraping")
    print("2. Data Processing: CSV mapping and standardization")
    print("3. Output: Standardized mapped_data.csv file")
    
    # Always use headless mode for automated execution
    headless_mode = True
    print(f"\nBrowser mode: Headless (automated execution)")
    print("Starting pipeline execution...\n")
    
    # Initialize and run pipeline
    pipeline = YaleSOMDataPipeline(headless=headless_mode)
    results = pipeline.run_pipeline()
    
    # Exit with appropriate code
    exit_code = 0 if results["success"] else 1
    
    if results["success"]:
        print("\n🎉 Pipeline completed successfully!")
        print("📄 Output file: mapped_data.csv")
        print("📊 Data ready for analysis")
    else:
        print("\n❌ Pipeline failed!")
        print("📋 Check orchestrator.log for detailed error information")
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()