# In visualization/realtime_plot.py

import matplotlib.pyplot as plt
import matplotlib.animation as animation
import numpy as np
from collections import deque

class RealtimePlot:
    """
    Manages a live plot for vibration signals, feature trends, and FFT.
    """
    def __init__(self, sampling_rate, buffer_size, history_len=100):
        self.sampling_rate = sampling_rate
        self.buffer_size = buffer_size
        self.history_len = history_len  # Store history_len as instance variable
        
        # Create figure with 3 subplots
        self.fig, (self.ax1, self.ax2, self.ax3) = plt.subplots(3, 1, figsize=(12, 8))
        
        # Time domain plot (ax1) with proper time axis
        time_axis = np.arange(buffer_size) / sampling_rate  # Convert to seconds
        self.line1, = self.ax1.plot(time_axis, np.zeros(buffer_size), 'b-')
        self.ax1.set_title("Real-time Vibration Signal")
        self.ax1.set_xlabel("Time (seconds)")
        self.ax1.set_ylabel("Acceleration (g)")
        self.ax1.set_xlim(0, buffer_size/sampling_rate)
        self.ax1.set_ylim(-2, 2)  # Adjust based on your sensor range
        self.ax1.grid(True)

        # Add time window indicator
        self.ax1.text(0.02, 0.95, f"Window: {buffer_size/sampling_rate:.3f} seconds", 
                     transform=self.ax1.transAxes, 
                     bbox=dict(facecolor='white', alpha=0.7))

        # Feature trends plot (ax2)
        self.time_history = []
        self.feature_history = {'rms': [], 'kurtosis': []}
        self.step = 0
        
        self.line_rms, = self.ax2.plot([], [], 'g-', label='RMS')
        self.line_kurt, = self.ax2.plot([], [], 'r-', label='Kurtosis')
        self.ax2.set_title("Feature Trends")
        self.ax2.set_xlabel("Time Step")
        self.ax2.set_ylabel("Value")
        self.ax2.set_ylim(0, 20)
        self.ax2.grid(True)
        self.ax2.legend()

        # FFT plot (ax3)
        self.line3, = self.ax3.plot([], [], 'm-', label='FFT')
        self.ax3.set_title("Real-time Frequency Spectrum")
        self.ax3.set_xlabel("Frequency (Hz)")
        self.ax3.set_ylabel("Magnitude")
        self.ax3.set_xlim(0, 2000)
        self.ax3.set_ylim(0, 0.5)
        self.ax3.grid(True)

        # Create fault frequency indicators
        self.fault_lines = []
        self.fault_annotations = []
        colors = ['r', 'c', 'y', 'k']  # Colors for BPFO, BPFI, BSF, FTF
        for i in range(4):
            line = self.ax3.axvline(0, color=colors[i], linestyle='--', lw=1, visible=False)
            self.fault_lines.append(line)
            ann = self.ax3.annotate('', xy=(0, 0), xytext=(0, 0), 
                                  bbox=dict(boxstyle='round,pad=0.5', fc='white', ec='gray', alpha=0.7),
                                  visible=False)
            self.fault_annotations.append(ann)

        # Configure better display
        plt.tight_layout(pad=2.0)
        
        # Initialize animation parameters
        self.ani = None
        self.update_func = None

    def run(self, update_func):
        """Start the animation with the given update function"""
        self.update_func = update_func
        self.ani = animation.FuncAnimation(
            self.fig,
            self._animate,
            interval=50,  # 20 FPS
            blit=True,
            cache_frame_data=False
        )
        plt.show()

    def _animate(self, frame):
        """Animation function wrapper"""
        if self.update_func:
            self.update_func(frame)
        # Return all artists that need to be redrawn
        return [self.line1, self.line_rms, self.line_kurt, self.line3] + self.fault_lines + self.fault_annotations

    def update(self, signal_data, features, freqs, mags, fault_freqs=None):
        """Update plot data"""
        # Update signal plot
        time_axis = np.arange(len(signal_data)) / self.sampling_rate
        self.line1.set_data(time_axis, signal_data)

        # Update features plot
        self.time_history.append(self.step)
        self.feature_history['rms'].append(features['rms'])
        self.feature_history['kurtosis'].append(features['kurtosis'])
        self.step += 1
        
        # Maintain history length
        if len(self.time_history) > self.history_len:
            self.time_history.pop(0)
            self.feature_history['rms'].pop(0)
            self.feature_history['kurtosis'].pop(0)

        self.line_rms.set_data(self.time_history, self.feature_history['rms'])
        self.line_kurt.set_data(self.time_history, self.feature_history['kurtosis'])

        # Update FFT plot
        self.line3.set_data(freqs, mags)

        # Update fault frequency lines if provided
        if fault_freqs:
            fault_names = ["BPFO", "BPFI", "BSF", "FTF"]
            y_lim = self.ax3.get_ylim()
            
            for i, name in enumerate(fault_names):
                freq = fault_freqs.get(name)
                if freq:
                    self.fault_lines[i].set_xdata([freq, freq])
                    self.fault_lines[i].set_ydata([0, y_lim[1]])
                    self.fault_lines[i].set_visible(True)
                    
                    self.fault_annotations[i].set_position((freq, y_lim[1] * 0.9))
                    self.fault_annotations[i].set_text(f"{name}\n{freq:.1f} Hz")
                    self.fault_annotations[i].set_visible(True)

        # Update axis limits as needed
        for ax in [self.ax1, self.ax2, self.ax3]:
            ax.relim()
            ax.autoscale_view()