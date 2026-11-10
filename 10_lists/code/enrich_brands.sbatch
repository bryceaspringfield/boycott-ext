#!/bin/bash
#SBATCH -J boycott_brands
#SBATCH -c 1
#SBATCH --mem=1G
#SBATCH -t 60
#SBATCH -o /home/baspring/projects/independent/boycott_ext/.temp/logs/%x_%j.out
cd /home/baspring/projects/independent/boycott_ext && /home/baspring/.conda/envs/browser/bin/python3 -I 10_lists/code/enrich_brands.py
