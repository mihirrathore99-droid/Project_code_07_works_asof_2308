import time
import queue
import threading
import logging

from opcua import Client, ua
from utils.logger import setup_logger
from config import OPCUA_SERVER_URL

logger = setup_logger()

def opcua_thread_task(server_url, data_queue, stop_event):
    """Acquire raw bytes from VSE100 RecordingData and log their form without decoding."""
    try:
        client = Client(server_url)
        client.connect()
        logger.info(f"Connected to OPC UA server at {server_url}")

        # Node handles
        rawdata_node = client.get_node("ns=3;s=ifm.VSE.192.168.0.1:4840.Binary.RawData")
        start_recording_method = client.get_node("ns=3;s=ifm.VSE.192.168.0.1:4840.Binary.RawData.StartRecording")
        status_node = client.get_node("ns=3;s=ifm.VSE.192.168.0.1:4840.Binary.RawData.Status")

        recording_data_node = client.get_node("ns=3;s=ifm.VSE.192.168.0.1:4840.Binary.RawData.RecordingData")
        size_node = client.get_node("ns=3;s=ifm.VSE.192.168.0.1:4840.Binary.RawData.RecordingData.Size")
        open_method = client.get_node("ns=3;s=ifm.VSE.192.168.0.1:4840.Binary.RawData.RecordingData.Open")
        read_method = client.get_node("ns=3;s=ifm.VSE.192.168.0.1:4840.Binary.RawData.RecordingData.Read")
        close_method = client.get_node("ns=3;s=ifm.VSE.192.168.0.1:4840.Binary.RawData.RecordingData.Close")

        logger.info("OPC UA acquisition thread started; all nodes resolved.")

        SENSOR_ID = 0
        SAMPLING_RATE = 50000
        DURATION = 1

        while not stop_event.is_set():
            file_handle = None
            try:
                # 1️⃣ Start recording
                rawdata_node.call_method(
                    start_recording_method,
                    ua.Variant(SENSOR_ID, ua.VariantType.Int32),
                    ua.Variant(SAMPLING_RATE, ua.VariantType.Int32),
                    ua.Variant(DURATION, ua.VariantType.Int32)
                )

                # 2️⃣ Wait for ready state
                start_time = time.time()
                while status_node.get_value() != 2:
                    if time.time() - start_time > 5:
                        raise TimeoutError("Recording timed out.")
                    time.sleep(0.05)

                # 3️⃣ Get file size
                data_size = size_node.get_value()
                logger.info(f"Recording finished; reported size = {data_size} bytes.")
                if data_size <= 0:
                    continue

                # 4️⃣ Open file in read mode
                file_handle = recording_data_node.call_method(
                    open_method, ua.Variant(1, ua.VariantType.Byte)
                )
                logger.info(f"Opened file handle {file_handle}")

                # 5️⃣ Read entire file
                raw_obj = recording_data_node.call_method(
                    read_method,
                    ua.Variant(file_handle, ua.VariantType.UInt32),
                    ua.Variant(data_size, ua.VariantType.Int32)
                )

                # 6️⃣ Inspect type & content (no decoding yet)
                if isinstance(raw_obj, ua.Variant):
                    raw_data = raw_obj.Value
                    logger.info(f"Read result wrapped in ua.Variant: inner type={type(raw_data)}")
                else:
                    raw_data = raw_obj
                    logger.info(f"Read result type={type(raw_data)}")
                export_path = f"capture_{int(time.time())}.json"
                try:
                    with open(export_path, "wb") as f:
                        if isinstance(raw_data, (bytes, bytearray)):
                            f.write(raw_data)
                        else:
                            f.write(bytes(raw_data))
                    logger.info(f"Exported JSON blob to {export_path}")
                except Exception as e:
                    logger.error(f"Failed to export JSON blob: {e}")
                # Length check
                try:
                    length = len(raw_data)
                except TypeError:
                    length = None
                logger.info(f"Length of raw_data: {length}")

                # Preview first/last bytes
                if length and hasattr(raw_data, '__getitem__'):
                    preview_count = min(20, length)
                    logger.info(f"First {preview_count} elements: {list(raw_data[:preview_count])}")
                    logger.info(f"Last {preview_count} elements: {list(raw_data[-preview_count:])}")

                # Alignment check
                if length:
                    logger.info(f"Divisible by 4? {length % 4 == 0}, Divisible by 2? {length % 2 == 0}")

                # Push raw into queue if needed downstream
                data_queue.put({
                    "raw_data": raw_data,
                    "length": length,
                    "timestamp": time.time()
                })

            except Exception as e:
                logger.error(f"Acquisition loop error: {e}", exc_info=True)
                time.sleep(1)
            finally:
                if file_handle is not None:
                    try:
                        recording_data_node.call_method(
                            close_method, ua.Variant(file_handle, ua.VariantType.UInt32)
                        )
                        logger.info(f"Closed file handle {file_handle}")
                    except Exception as e:
                        logger.error(f"Error closing file handle: {e}")

    except Exception as e:
        logger.error(f"OPC UA setup failed: {e}", exc_info=True)
    finally:
        try:
            client.disconnect()
        except:
            pass
        logger.info("OPC UA acquisition thread stopped.")


def main():
    logger.info("Starting raw data form inspection...")
    data_queue = queue.Queue(maxsize=5)
    stop_event = threading.Event()

    opcua_thread = threading.Thread(
        target=opcua_thread_task,
        args=(OPCUA_SERVER_URL, data_queue, stop_event),
        daemon=True
    )
    opcua_thread.start()

    try:
        while not stop_event.is_set():
            try:
                pkt = data_queue.get(timeout=1)
                logger.info(f"Queue packet summary: length={pkt['length']}, type={type(pkt['raw_data'])}")
            except queue.Empty:
                pass
    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
    finally:
        stop_event.set()
        opcua_thread.join(timeout=2)
        logger.info("Shutdown complete.")


if __name__ == "__main__":
    main()
