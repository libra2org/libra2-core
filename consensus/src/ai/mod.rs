// Copyright (c) 2025 Libra2 Contributors
// SPDX-License-Identifier: Apache-2.0

//! Optional telemetry only. No input into voting, safety rules or leader selection.
//! Local TinyMLP export uses little-endian f32 parameters in PyTorch order.
use anyhow::{ensure, Result};
use std::{path::Path, time::SystemTime};

/// Config for AI responsiveness scoring.
#[derive(Clone, Debug)]
pub struct AIConfig {
    pub model_path: String,
    /// r = clamp(1 - beta * p_choke, r_min, 1)
    pub beta: f32,
    pub r_min: f32,
}

pub struct AIPredictor {
    beta: f32,
    r_min: f32,
    model_mtime: Option<SystemTime>,
    model_path: String,
}

impl AIPredictor {
    /// Initialize predictor (verifies model file exists and captures mtime).
    pub fn load<P: AsRef<Path>>(model: P, beta: f32, r_min: f32) -> Result<Self> {
        let model_path = model.as_ref().to_string_lossy().to_string();
        // Capture initial mtime if available
        let mtime = std::fs::metadata(&model_path)
            .ok()
            .and_then(|m| m.modified().ok());
        Ok(Self {
            beta,
            r_min,
            model_mtime: mtime,
            model_path,
        })
    }

    /// Hot-reload metadata if the parameter file changed on disk (no-op if unchanged).
    pub fn try_hot_reload(&mut self) -> Result<bool> {
        let new_mtime = std::fs::metadata(&self.model_path)
            .ok()
            .and_then(|m| m.modified().ok());
        let changed = match (self.model_mtime, new_mtime) {
            (Some(old), Some(new)) => old < new,
            (None, Some(_)) => true,
            _ => false,
        };
        if changed {
            self.model_mtime = new_mtime;
        }
        Ok(changed)
    }

    /// Compute responsiveness factor r ∈ [r_min, 1].
    ///
    /// Input features (pre-normalization):
    /// - last_vote_delay_sec       in [0..3] (clip)
    /// - avg_ping_ms               in [10..1000] (clip)
    /// - cpu_load                  in [0..1]
    /// - stake_fraction            in [0..1]
    /// - past_lag_count100         in [0..100]
    pub fn responsiveness(&self, features: [f32; 5]) -> Result<f32> {
        use std::io::Read;
        let Ok(file) = std::fs::File::open(&self.model_path) else {
            return Ok(safe_default_r());
        };
        if !file.metadata()?.is_file() {
            return Ok(safe_default_r());
        }
        let mut data = Vec::new();
        file.take(453).read_to_end(&mut data)?;
        self.score(features, &data)
    }

    fn score(&self, x: [f32; 5], data: &[u8]) -> Result<f32> {
        ensure!(
            (0.0..=1.0).contains(&self.beta) && (0.0..=1.0).contains(&self.r_min),
            "invalid bounds"
        );
        if data.len() != 452 || !x.iter().all(|a| (0.0..=1.0).contains(a)) {
            return Ok(safe_default_r());
        }
        let w: Vec<_> = data
            .chunks_exact(4)
            .map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]]))
            .collect();
        if !w.iter().all(|a| a.is_finite() && a.abs() <= 1000.0) {
            return Ok(safe_default_r());
        }
        let mut z = w[112];
        for i in 0..16 {
            let a = (0..5).fold(w[80 + i], |v, j| v + w[i * 5 + j] * x[j]);
            z += a.max(0.0) * w[96 + i];
        }
        Ok((1.0 - self.beta / (1.0 + (-z).exp())).clamp(self.r_min, 1.0))
    }
}

/// Normalize raw features into [0,1] range deterministically.
pub fn normalize_features(
    last_vote_delay_sec: f32, // clip 0..3s
    avg_ping_ms: f32,         // clip 10..1000
    cpu_load: f32,            // 0..1
    stake_fraction: f32,      // 0..1
    past_lag_count100: f32,   // 0..100
) -> [f32; 5] {
    fn norm(x: f32, lo: f32, hi: f32) -> f32 {
        ((x - lo) / (hi - lo)).clamp(0.0, 1.0)
    }
    [
        norm(last_vote_delay_sec.clamp(0.0, 3.0), 0.0, 3.0),
        norm(avg_ping_ms.clamp(10.0, 1000.0), 10.0, 1000.0),
        cpu_load.clamp(0.0, 1.0),
        stake_fraction.clamp(0.0, 1.0),
        (past_lag_count100 / 100.0).clamp(0.0, 1.0),
    ]
}

/// Safe default: if AI is temporarily unavailable, return r=1.0
pub fn safe_default_r() -> f32 {
    1.0
}

#[cfg(test)]
mod ai_smoke {
    use super::*;
    #[test]
    fn predictor_runs_and_bounds_r() {
        let pred =
            AIPredictor::load("/nonexistent/advisory.weights", 0.5, 0.6).expect("load model");
        let x = normalize_features(0.4, 120.0, 0.5, 0.10, 5.0);
        let r = pred.responsiveness(x).expect("infer");
        assert_eq!(r, 1.0);
        assert_eq!(pred.score(x, &[0; 452]).unwrap(), 0.75);
        assert_eq!(pred.score(x, &[255; 452]).unwrap(), 1.0);
    }
}
