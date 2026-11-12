#!/bin/bash
#SBATCH -J boycott_stress
#SBATCH -c 2
#SBATCH --mem=4G
#SBATCH -t 20
#SBATCH -o /home/baspring/projects/independent/boycott_ext/.temp/logs/%x_%j.out
cd /home/baspring/projects/independent/boycott_ext && /home/baspring/.conda/envs/browser/bin/python3 -I 20_extension/code/stress_ext.py
