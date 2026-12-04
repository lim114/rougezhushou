import threading
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QPushButton, QLabel, QComboBox, QPlainTextEdit, QLineEdit, QCheckBox
from rouge.platform.credentials import read_key
from rouge.ui.ui_state import replace_text, append_text

class ChatWorkspace:
    def make_chat_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        form = QFormLayout()
        self.chat_form=form
        connection=QWidget();connection_layout=QVBoxLayout(connection)
        self.mode = QComboBox()
        self.mode.addItems(['ChatGPT 普通聊天','服务商 API'])
        form.addRow('连接方式',self.mode)
        self.desktop_threads = QComboBox()
        form.addRow('普通 ChatGPT 会话',self.desktop_threads)
        desktop_buttons=QHBoxLayout()
        self.desktop_refresh=QPushButton('刷新会话')
        self.desktop_refresh.clicked.connect(lambda:self.desktop_request('refresh'))
        desktop_buttons.addWidget(self.desktop_refresh)
        self.desktop_bind=QPushButton('绑定所选会话')
        self.desktop_bind.clicked.connect(self.bind_desktop)
        desktop_buttons.addWidget(self.desktop_bind)
        self.desktop_read=QPushButton('刷新回复 / 确认送达')
        self.desktop_read.clicked.connect(lambda:self.desktop_request('read'))
        desktop_buttons.addWidget(self.desktop_read)
        form.addRow(desktop_buttons);self.chat_desktop_buttons=desktop_buttons
        self.profile = QLineEdit('default')
        form.addRow('配置名称 / 凭据名',self.profile)
        self.base_url = QLineEdit('https://api.deepseek.com')
        form.addRow('API 基础地址',self.base_url)
        self.protocol = QComboBox()
        self.protocol.addItem('Chat Completions','chat_completions')
        self.protocol.addItem('Responses','responses')
        form.addRow('API 协议',self.protocol)
        self.model = QLineEdit()
        self.model.setPlaceholderText('填写服务商提供的模型标识')
        form.addRow('模型',self.model)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText('本次使用；保存后从 Windows 凭据管理器读取')
        form.addRow('API Key',self.key)
        self.context = QCheckBox('附带本局信息与计算结果')
        self.context.setToolTip('发送已读取的本局信息、难度、结局预设与本地计算结果。')
        self.context.setChecked(True)
        form.addRow(self.context)
        connection_layout.addLayout(form)
        buttons = QHBoxLayout()
        save = QPushButton('保存连接设置')
        save.clicked.connect(self.save_settings)
        buttons.addWidget(save)
        connection_layout.addLayout(buttons)
        from rouge.ui.collapsible_section import QCollapsible
        self.chat_connection_fold=QCollapsible('连接设置',collapsedIcon='›',expandedIcon='⌄')
        self.chat_connection_fold.setContent(connection);self.chat_connection_fold.collapse(animate=False);layout.addWidget(self.chat_connection_fold)
        self.chat_status = QLabel('展开连接设置，选择并绑定普通 ChatGPT 会话。')
        self.chat_status.setWordWrap(True)
        layout.addWidget(self.chat_status)
        self.transcript = QPlainTextEdit()
        self.transcript.setReadOnly(True)
        layout.addWidget(self.transcript,1)
        self.question = QPlainTextEdit()
        self.question.setPlaceholderText('输入问题')
        self.question.setMaximumHeight(110)
        layout.addWidget(self.question)
        buttons = QHBoxLayout()
        self.send_button = QPushButton('发送')
        self.send_button.clicked.connect(self.send_chat)
        buttons.addWidget(self.send_button)
        cancel = QPushButton('取消等待 / 后续回读')
        cancel.clicked.connect(self.cancel_chat)
        buttons.addWidget(cancel)
        clear = QPushButton('清空本地聊天');clear.clicked.connect(self.clear_chat);buttons.addWidget(clear)
        layout.addLayout(buttons)
        self.mode.currentIndexChanged.connect(self.chat_mode_changed)
        self.chat_mode_changed(0)
        return tab

    def chat_mode_changed(self,index):
        pending=self.desktop_snapshot and (self.desktop_snapshot['states']['chat']['running'] or self.desktop_snapshot['states']['chat']['pending'])
        if self.chat_busy or self.desktop_request_busy or pending:
            self.mode.blockSignals(True)
            self.mode.setCurrentIndex(self.last_chat_mode)
            self.mode.blockSignals(False)
            self.chat_status.setText('当前请求尚未结束或送达未确认，请先刷新回复。')
            return
        self.last_chat_mode=index
        self.history.clear()
        self.transcript.clear()
        for field in (self.profile,self.base_url,self.protocol,self.model,self.key):
            field.setEnabled(index==1);self.chat_form.setRowVisible(field,index==1)
        self.chat_form.setRowVisible(self.desktop_threads,index==0);self.chat_form.setRowVisible(self.chat_desktop_buttons,index==0)
        for field in (self.desktop_threads,self.desktop_refresh,self.desktop_bind,self.desktop_read):field.setEnabled(index==0)
        if self.chat_connection_fold.isExpanded():self.chat_connection_fold.expand(animate=False)
        self.chat_status.setText('连接设置中选择并绑定普通 ChatGPT 会话。' if index==0 else '连接设置中填写服务商地址、模型与密钥。')
        if index==0 and self.desktop_snapshot:self.desktop_state_received(self.desktop_snapshot)

    def desktop_request(self,method,**arguments):
        if self.desktop_request_busy or self.closing:return
        self.desktop_request_busy=True
        self.send_button.setEnabled(False)
        self.chat_status.setText('正在连接客户端后台…')
        def work():
            try:self.desktop.request(method,**arguments)
            except Exception as error:self.events.error.emit('desktop',str(error))
            finally:self.events.chat_done.emit(False)
        threading.Thread(target=work,daemon=True).start()

    def bind_desktop(self):
        target=self.desktop_threads.currentData()
        if not target:
            self.chat_status.setText('请先刷新并选择普通 ChatGPT 会话。')
            return
        self.desktop_request('bind',threadId=target)

    def desktop_state_received(self,snapshot):
        if self.closing:return
        self.desktop_snapshot=snapshot
        if self.workspace is None:
            return
        selected=self.desktop_threads.currentData()
        self.desktop_threads.blockSignals(True)
        self.desktop_threads.clear()
        for thread in snapshot['threads']:
            if thread['kind']=='chatgpt':self.desktop_threads.addItem(thread['title'],thread['id'])
        state=snapshot['states']['chat']
        choice=self.desktop_threads.findData(selected)
        if choice<0:choice=self.desktop_threads.findData(state['threadId'])
        if choice>=0:self.desktop_threads.setCurrentIndex(choice)
        self.desktop_threads.blockSignals(False)
        if self.mode.currentIndex()!=0:return
        busy=state['running'] or state['pending'] or self.desktop_request_busy
        self.send_button.setEnabled(not busy)
        status=snapshot.get('error') or state.get('error') or state['progress']
        self.chat_status.setText(status+(' · 不会自动重发。' if state['pending'] else ''))
        key=('desktop',state['threadId'])
        replace_text(self.transcript,'绑定会话：'+(state['title'] or '未绑定')+'\n'+state['progress']+'\n\n'+state['output'],
                     preserve=self.transcript_key==key,follow_tail=True)
        self.transcript_key=key

    def desktop_context(self):
        observed=self.observation
        if observed:
            stage=observed.get('stage')
            compact_stage=None
            if stage:
                compact_stage={'name':stage['name'],'confidence':stage['confidence'],'variants':[]}
                for variant in stage['variants']:
                    preview=variant.get('preview') or {}
                    compact_stage['variants'].append({'id':variant['id'],'isElite':variant.get('isElite'),
                        'possible_enemies':[{'name':enemy['name'],'reference_stats':enemy['reference_stats']} for enemy in preview.get('possible_enemies',[])],
                        'notice':'候选敌人；参考属性未应用本局难度及其他修正。'})
            observed={'captured_at':observed.get('captured_at'),'page':observed['page'],
                      'nodes':[{'type':n['type'],'confidence':n['confidence']} for n in observed['nodes']],
                      'stage':compact_stage,'limitations':observed['limitations']}
            observed['map']=(self.observation or {}).get('map')
        return {'observation':observed,'damage':self.damage_result,'run_state':self.run.state,
                'difficulty_preset':self.difficulty.currentData(),'ending_preset':self.ending.currentData()}

    def send_chat(self):
        from rouge.platform.chat import ProviderConfig, stream_chat
        from rouge.data_ref.information_scope import analysis_system_prompt,desktop_analysis_prompt
        from rouge.cli import ReadOnlyTools
        if self.chat_busy or self.desktop_request_busy:
            return
        question = self.question.toPlainText().strip()
        if not question:
            return
        if self.mode.currentIndex()==0:
            state=self.desktop_snapshot and self.desktop_snapshot['states']['chat']
            if not state or not state['threadId']:
                self.chat_status.setText('请先刷新、选择并绑定普通 ChatGPT 会话。')
                return
            if state['running'] or state['pending']:
                self.chat_status.setText('已有请求待确认；请刷新回复，不要重复发送。')
                return
            text=desktop_analysis_prompt(question,self.desktop_context() if self.context.isChecked() else None)
            if len(text)>18000:
                self.chat_status.setText('问题和上下文超过 18000 字；请缩短问题或关闭本次上下文。')
                return
            self.desktop_request('send',text=text)
            return
        key = self.key.text() or read_key(self.profile.text().strip())
        if not key:
            self.chat_status.setText('请填写 API Key，或先保存该配置的凭据。')
            return
        config = ProviderConfig(self.base_url.text().strip(),self.model.text().strip(),self.protocol.currentData())
        if not config.model:
            self.chat_status.setText('请填写模型标识。')
            return
        messages = list(self.history)
        state=None
        if self.context.isChecked():
            state = {'observation':self.observation,'damage':self.damage_result,
                     'run_state':self.run.state,
                     'difficulty_preset':self.difficulty.currentData(),'ending_preset':self.ending.currentData()}
        messages.insert(0,{'role':'system','content':analysis_system_prompt(state)})
        messages.append({'role':'user','content':question})
        self.pending_question = question
        self.answer = ''
        self.chat_busy = True
        self.cancel_event = threading.Event()
        cancel_event = self.cancel_event
        self.send_button.setEnabled(False)
        self.transcript.appendPlainText('你：'+question+'\n助手：')
        self.question.clear()
        self.chat_status.setText('正在请求服务商…')
        tools = ReadOnlyTools()
        def work():
            success = False
            try:
                for chunk in stream_chat(config,messages,key,cancel_event,tools=tools.schemas(),dispatch=tools.dispatch):
                    self.events.chunk.emit(chunk)
                success = not cancel_event.is_set()
            except Exception as error:
                self.events.error.emit('chat',str(error))
            finally:
                self.events.chat_done.emit(success)
        threading.Thread(target=work,daemon=True).start()

    def chat_chunk(self, text):
        if self.cancel_event.is_set() or self.closing:
            return
        self.answer += text
        append_text(self.transcript,text)

    def chat_finished(self, success):
        if self.desktop_request_busy:
            self.desktop_request_busy=False
            if self.desktop_snapshot and self.mode.currentIndex()==0:
                state=self.desktop_snapshot['states']['chat']
                self.send_button.setEnabled(not (state['running'] or state['pending']))
            else:self.send_button.setEnabled(True)
            return
        self.chat_busy = False
        self.send_button.setEnabled(True)
        if success and not self.cancel_event.is_set():
            self.history.extend([{'role':'user','content':self.pending_question},{'role':'assistant','content':self.answer}])
            self.chat_status.setText('回答完成。')
        elif self.cancel_event.is_set():
            self.chat_status.setText('已取消本地等待；服务商可能仍在生成，本次未加入聊天上下文。')

    def cancel_chat(self):
        if self.mode.currentIndex()==0:
            self.chat_status.setText('客户端请求仍由后台监测；可在客户端停止对应回复。刷新可确认结果，不会重发。')
            return
        self.cancel_event.set()
        self.chat_status.setText('已取消后续回读；等待当前网络读取结束，服务商可能仍在生成。')

    def clear_chat(self):
        if self.mode.currentIndex()==0:
            self.transcript.clear()
            self.chat_status.setText('仅清空本地显示；客户端会话和待确认发送保持。')
            return
        if self.chat_busy:
            self.chat_status.setText('请等当前请求结束后清空聊天。')
            return
        self.history.clear()
        self.transcript.clear()
